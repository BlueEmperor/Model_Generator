"""Projets, migration et clés Drive, sans réseau : uv run tests/lancer.py projets"""

import base64
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from PIL import Image
from scipy.spatial.transform import Rotation

import camera
import config
import jobs
import migrate
import pipeline
import projects
import server
import settings
import storage
from contextlib import nullcontext

from services import blender, colab, flow, sandbox, trellis_local
from snapshot import live, snapshot
from state import card, load_json, save_json, setting
from steps import clay, rebuild, trellis, views


class Base(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        saved = dict(vars(config))  # `settings.started` modifie config
        self.addCleanup(lambda: vars(config).update(saved))
        vars(config).update(
            PROJECTS_DIR=self.root / "Mes projets", PROJECTS_FILE=self.root / "projets.json", SETTINGS_FILE=self.root / "reglages.json",
            AGENT="codex", AGENT_MODEL="gpt-6.3-astra", AGENT_EFFORT="high",  # pas les réglages de l'utilisateur
            PROPOSALS=4, TRELLIS_ON="colab", RAW_MODEL="TRELLIS.2", TRELLIS=config.TRELLIS | {"texture_size": 4096},
        )
        silence = patch("builtins.print")
        silence.start()
        self.addCleanup(silence.stop)
        self.queue = jobs.Queue()

    def project(self, name):
        id = projects.create(name)
        return id, projects.roots()[id]

    def asset(self, root, name="Coffre", color="red"):
        [asset] = projects.create_assets(root, [{"name": name}], settings.latest())
        projects.edit(asset, {"description": f"un coffre {color}"})
        Image.new("RGBA", (8, 8), color).save(asset / "hero_cut.png")
        return asset

    def seen(self, project="", slug=""):
        return snapshot(project, slug, self.queue)


class Projets(Base):
    def test_deux_coffres_et_un_deplacement(self):
        """La condition du lot 1 : deux projets avec un « Coffre » chacun, l'un est déplacé, chacun retrouve ses résultats."""
        (forge, forge_root), (ruins, ruins_root) = self.project("Forge"), self.project("Été à Rome")
        first, second = self.asset(forge_root, color="red"), self.asset(ruins_root, color="blue")
        self.assertNotEqual(first.name, second.name)
        projects.update_project(forge_root, output=str(forge_root / "Modèles"))
        urls = [self.seen(slug=a.name)["asset"]["media"]["hero"] for a in (first, second)]
        self.assertNotEqual(*urls)
        self.assertIn(first.name, urls[0])

        moved = self.root / "ailleurs" / "Forge déplacée"
        moved.parent.mkdir()
        forge_root.rename(moved)
        data = self.seen()
        self.assertEqual({p["id"]: p["missing"] for p in data["projects"]}, {forge: True, ruins: False})
        self.assertEqual([a["slug"] for a in data["assets"]], [second.name])  # l'autre projet marche toujours
        self.assertEqual(projects.open_folder(str(moved)), {"project": forge})
        self.assertEqual(projects.read(moved)["output"], str(moved / "Modèles"))
        self.assertEqual(projects.find(first.name), moved / "objets" / first.name)
        self.assertEqual((moved / "objets" / first.name / "hero_cut.png").read_bytes()[:4], b"\x89PNG")
        with Image.open(projects.find(first.name) / "hero_cut.png") as image:
            self.assertEqual(image.getpixel((0, 0)), (255, 0, 0, 255))
        self.assertEqual(len(projects.known()), 2)

    def test_copie_d_un_projet(self):
        forge, root = self.project("Forge")
        asset = self.asset(root)
        key = trellis._key(asset)
        group, child = self.asset(root, "Groupe"), self.asset(root, "Variante")
        projects.update(child, parent=group.name)
        projects.trash(child, group.name)
        projects.trash(group)
        projects.update_project(root, drive=["canon-1a2b3c-0011"], output=str(root / "Modèles"))
        twin = self.root / "copie"
        shutil.copytree(root, twin)
        before = config.PROJECTS_FILE.read_text()
        self.assertEqual(projects.open_folder(twin), {"copy": str(root)})  # il faut choisir
        self.assertEqual(config.PROJECTS_FILE.read_text(), before)

        new = projects.open_folder(twin, "clone")["project"]
        self.assertNotEqual(new, forge)
        self.assertEqual([projects.read(one)["output"] for one in (twin, root)], [str(twin / "Modèles"), str(root / "Modèles")])  # pas chez l'original
        [clone] = projects.assets_in(twin)
        self.assertRegex(clone.name, "^coffre-[0-9a-f]{6}$")
        self.assertNotEqual(clone.name, asset.name)
        self.assertEqual(card(clone)["description"], "un coffre red")
        trashed = projects.assets_in(twin, projects.TRASH)
        self.assertFalse({a.name for a in trashed} & {group.name, child.name})
        self.assertEqual(({card(a)["group_trashed"] for a in trashed}, projects.read(twin)["drive"]), ({None, trashed[0].name}, []))
        fresh = trellis._key(clone)
        self.assertNotEqual(fresh, key)
        self.assertNotIn(key, load_json(clone / "drive.json")["former"])  # le nettoyage de Drive ne doit pas viser l'original
        self.assertEqual(trellis._key(asset), key)

        broken = self.root / "copie abîmée"
        shutil.copytree(root, broken)
        (broken / "objets" / asset.name / "objet.json").write_text("{")
        projects.open_folder(broken, "clone")
        self.assertNotEqual(projects.assets_in(broken)[0].name, asset.name)

        projects.update_project(root, output=str(self.root / "Modèles"))
        third = self.root / "autre copie"
        shutil.copytree(root, third)
        self.assertEqual(projects.open_folder(third, "attach"), {"project": forge})
        self.assertEqual((projects.roots()[forge], projects.read(third)["output"]), (third, str(self.root / "Modèles")))  # hors du projet : inchangé

    def test_deplacement(self):
        """Copié, comparé, puis ouvert ailleurs. Un échec laisse la source en place, et l'ancien dossier n'est retiré que s'il n'a pas changé."""
        forge, root = self.project("Forge")
        asset, gone = self.asset(root), self.asset(root, "Canon")
        projects.trash(gone)
        projects.update_project(root, output=str(root / "Modèles"))
        before = projects.contents(root)
        for wrong in ("relatif", root / "dedans", self.root, "/proc/nulle/part"):
            with self.assertRaises(ValueError):
                projects.destination(root, str(wrong))
        target = projects.destination(root, str(self.root / "disque" / "Forge"))
        with patch.object(projects.shutil, "disk_usage", return_value=SimpleNamespace(free=10)), self.assertRaisesRegex(ValueError, "Go"):
            projects.destination(root, str(target))
        real = shutil.copytree

        def damaged(source, copy, *args, **options):
            real(source, copy, *args, **options)
            (Path(copy) / "projet.json").write_text("abîmé") if (Path(copy) / "projet.json").exists() else None
        with patch.object(projects.shutil, "copytree", damaged), self.assertRaisesRegex(RuntimeError, "diffère"):
            projects.relocate(root, target)
        self.assertEqual((projects.contents(root), projects.roots()[forge], list(target.parent.iterdir())), (before, root, []))

        projects.relocate(root, target)
        self.assertEqual((projects.roots()[forge], projects.contents(root), projects.find(asset.name).parent.parent), (target, before, target))
        self.assertEqual((projects.read(target)["output"], projects.assets_in(target, projects.TRASH)[0].name), (str(target / "Modèles"), gone.name))
        (root / "ajout.txt").write_text("à garder")
        with self.assertRaisesRegex(ValueError, "a changé"):
            projects.remove_old(forge)
        (root / "ajout.txt").unlink()
        projects.remove_old(forge)
        self.assertEqual((root.exists(), target.is_dir()), (False, True))
        with self.assertRaises(ValueError):
            projects.remove_old(forge)

    def test_dossiers_refuses(self):
        forge, root = self.project("Forge")
        for wrong in ("relatif", self.root / "absent", self.root):
            with self.assertRaises(ValueError):
                projects.open_folder(wrong)
        with self.assertRaisesRegex(ValueError, "existe déjà"):
            projects.create("Forge")
        with patch.object(config, "PROJECTS_DIR", root / "objets"), self.assertRaisesRegex(ValueError, "intérieur"):
            projects.create("Dedans")
        save_json(projects.read(root) | {"format": 99}, root / "projet.json")
        with self.assertRaisesRegex(ValueError, "plus récente"):
            projects.open_folder(root)
        (root / "projet.json").write_text("{")
        with self.assertRaisesRegex(ValueError, "illisible"):
            projects.open_folder(root)
        self.assertEqual(self.seen()["assets"], [])

    def test_dossier_ordinaire_ou_fiche_abimee(self):
        """Un dossier quelconque n'est pas un objet, et une fiche abîmée ne cache pas les autres."""
        _, root = self.project("Forge")
        (root / "objets" / "notes").mkdir()
        (root / "objets" / "lien").symlink_to(self.root)
        good, bad = self.asset(root), self.asset(root, "Canon")
        (bad / "objet.json").write_text("{")
        lines = {a["slug"]: a for a in self.seen(slug=bad.name)["assets"]}
        self.assertEqual(lines.keys(), {good.name, bad.name})
        self.assertIn("Problème", lines[bad.name]["steps"][0]["message"])
        self.assertEqual(lines[good.name]["steps"][1]["status"], "ready")

    def test_un_projet_incomplet_ne_bloque_pas_les_autres(self):
        (forge, root), (empty, empty_root) = self.project("Forge"), self.project("Vide")
        asset = self.asset(root)
        (empty_root / "objets").rmdir()  # certains outils de copie oublient les dossiers vides
        data = self.seen(slug=asset.name)
        self.assertEqual({p["id"]: p["missing"] for p in data["projects"]}, {forge: False, empty: True})
        self.assertEqual(data["asset"]["slug"], asset.name)
        with self.assertRaisesRegex(ValueError, "objets/"):
            projects.open_folder(empty_root)

        (asset / "views" / "attempts").mkdir(parents=True)
        Image.new("RGB", (4, 4)).save(asset / "views" / "attempts" / "front_01.png")  # sans son rendu argile
        self.assertIsNone(self.seen(slug=asset.name)["asset"]["views"][0]["attempts"][0]["score"])

    def test_projet_vu_par_un_lien(self):
        """Déplacé, avec un lien à l'ancienne place : c'est le même projet, pas une copie."""
        forge, root = self.project("Forge")
        moved = self.root / "disque"
        root.rename(moved)
        root.symlink_to(moved)
        self.assertEqual(projects.open_folder(root), {"project": forge})
        self.assertEqual(projects.roots()[forge], moved)

    def test_objet_copie_a_la_main(self):
        """Le même dossier d'objet dans deux projets : signalé, et corrigé en le renommant."""
        (_, root), (_, other) = self.project("Forge"), self.project("Ruines")
        asset = self.asset(root)
        twin = other / "objets" / asset.name
        shutil.copytree(asset, twin)
        first, second = self.seen()["assets"]
        self.assertEqual((first["steps"][0]["status"], second["steps"][0]["status"]), ("done", "error"))
        self.assertIn("même identifiant", second["steps"][0]["message"])
        twin.rename(twin.with_name("coffre-bis"))
        self.assertEqual([a["steps"][0]["status"] for a in self.seen()["assets"]], ["done", "done"])

    def test_brouillon(self):
        _, root = self.project("Forge")
        a, b = projects.create_assets(root, [{"name": "Coffre"}, {"name": "Coffre"}], settings.latest())  # deux titres identiques
        self.assertEqual([x["slug"] for x in self.seen()["assets"]], [a.name, b.name])
        self.assertEqual(live(a, self.queue), (0, "draft"))
        projects.edit(a, {"description": "un coffre", "name": "Grand, coffre", "folder": "Décor"})
        self.assertEqual((live(a, self.queue), live(b, self.queue)), ((0, "ready"), (0, "draft")))
        self.assertEqual(self.seen()["projects"][0]["folders"], ["Décor"])
        self.assertTrue(a.is_dir())  # renommer ne déplace rien
        self.assertFalse((a / "request.json").exists())
        for wrong in ({"name": "  "}, {"slug": "x"}, {"description": None}):
            with self.assertRaises(ValueError):
                projects.edit(a, wrong)

    def test_etape_finie_pendant_la_lecture(self):
        """Une étape finit entre deux lectures du disque : la page la voit encore en cours, jamais la suivante bloquée par rien."""
        _, root = self.project("Forge")
        asset = self.asset(root)  # son héros est là, mais `live` a répondu juste avant
        with patch("snapshot.live", return_value=(0, "stopped")):
            self.assertEqual([step["status"] for step in self.seen(slug=asset.name)["asset"]["steps"]], ["stopped", "blocked", "blocked", "blocked"])

    def test_references(self):
        """Ajouter, réordonner, retirer : la page renvoie les adresses qu'elle a reçues, ou une nouvelle image."""
        _, root = self.project("Forge")
        a, b = projects.create_assets(root, [{"name": "Coffre"}, {"name": "Coffre"}], settings.latest())
        Image.new("RGB", (4, 4), "red").save(self.root / "r.png")
        Image.new("RGB", (4, 4), "blue").save(self.root / "b.png")
        red, blue = ({"name": n, "url": "data:image/png;base64," + base64.b64encode((self.root / n).read_bytes()).decode()} for n in ("r.png", "b.png"))
        projects.edit(a, {"references": [red, blue]})
        shown = self.seen(slug=a.name)["asset"]["references"]
        self.assertEqual([one["name"] for one in shown], ["r.png", "b.png"])
        projects.edit(a, {"references": shown[::-1]})
        self.assertEqual([one["name"] for one in card(a)["references"]], ["b.png", "r.png"])
        before = card(a)
        for wrong in ({"name": "x", "url": "blob:http://x/1"}, {"name": "x", "url": f"files/{a.name}/hero"}):
            with self.assertRaises(ValueError):
                projects.edit(a, {"references": [blue, wrong]})
        with self.assertRaises(ValueError):
            projects.edit(b, {"references": shown})  # les images d'un autre objet
        self.assertEqual(card(a), before)

    def test_reglages_independants(self):
        _, root = self.project("Forge")
        a, b = self.asset(root), self.asset(root)
        settings.write(a, {"agent": "Claude", "agentModel": "claude-opus-5-6", "texture": "2048", "count": 7})
        self.assertEqual((setting(a, "AGENT"), setting(b, "AGENT")), ("claude", "codex"))
        self.assertEqual((setting(a, "TRELLIS")["texture_size"], setting(b, "TRELLIS")["texture_size"]), (2048, 4096))
        self.assertEqual(config.AGENT, "codex")  # préparer n'est pas utiliser
        self.assertFalse(config.SETTINGS_FILE.exists())
        for wrong in ({"agent": "Gemini"}, {"texture": "3"}, {"blender": "x"}, {"count": 3, "faces": 1}):
            with self.assertRaises(ValueError):
                settings.write(a, wrong)
        self.assertEqual(settings.of(a)["count"], 7)

        settings.started(a, "rebuild")  # l'étape démarre : ses valeurs, et elles seules, deviennent celles des prochains objets
        [new] = projects.create_assets(root, [{"name": "Canon"}], settings.latest())
        self.assertEqual((settings.of(new)["agent"], settings.of(new)["texture"], settings.of(new)["count"]), ("Claude", "4096", 4))
        self.assertEqual(settings.of(b)["agent"], "ChatGPT")
        self.assertIsNone(self.seen(slug=a.name)["asset"]["run"]["agent"])  # rien n'est encore reconstruit
        (a / "rebuild").mkdir()
        self.assertEqual(self.seen(slug=a.name)["asset"]["run"]["agent"], "Claude")
        self.assertIsNone(self.seen(slug=b.name)["asset"]["run"]["agent"])

    def test_les_etapes_utilisent_les_reglages_de_l_objet(self):
        """Ce que chaque programme reçoit vraiment, avec deux objets réglés différemment."""
        _, root = self.project("Forge")
        a, b = self.asset(root), self.asset(root)
        settings.write(b, {"agent": "Gemini", "agentModel": "gemini-4-neon", "effort": "low", "clay": "1024", "model": "Nano Banana 2 Lite"})
        with patch.object(sandbox, "run", return_value=0) as run, patch.object(shutil, "which", return_value="/usr/bin/blender"):
            for asset in (a, b):
                rebuild.run_agent(asset, "consigne")
        commands = [call.args[0] for call in run.call_args_list]
        self.assertEqual([command[0] for command in commands], ["codex", "agy"])
        self.assertTrue({"gpt-6.3-astra", "model_reasoning_effort=high"} <= {*commands[0]})
        self.assertTrue({"gemini-4-neon", "low"} <= {*commands[1]})

        with patch.object(blender, "run") as run, patch.object(trellis, "raw_glb"):
            for asset in (a, b):
                clay._render(asset, 0)
        self.assertEqual([call.args[4] for call in run.call_args_list], [2048, 1024])
        with patch.object(flow, "open_page", nullcontext), patch.object(flow, "generate", return_value=[]) as generate:
            views.paint({a: ["front"], b: ["front"]})
        self.assertEqual([call.kwargs["models"][0] for call in generate.call_args_list], ["Nano Banana 3", "Nano Banana 2 Lite"])
        self.assertIn("un coffre red", generate.call_args.kwargs["requests"][0][0])  # la description, pas le nom du dossier
        settings.started(b, "views")
        self.assertEqual(settings.latest()["IMAGE_MODEL"], "Nano Banana 2 Lite")

    def test_heros_depose_a_la_main(self):
        _, root = self.project("Forge")
        asset = self.asset(root)
        shown = self.seen(slug=asset.name)["asset"]
        self.assertEqual([step["status"] for step in shown["steps"]], ["done", "ready", "blocked", "blocked"])
        self.assertEqual((shown["thumb"], shown["run"]["hero"], shown["series"][0]["mode"], shown["series"][0]["cut"]), ("hero", 1, "import", True))


class Drive(Base):
    """Un faux Drive : un dossier local à la place de rclone."""

    def setUp(self):
        super().setUp()
        self.drive = self.root / "drive"
        (self.root / "token").touch()
        config.HF_TOKEN_FILE = self.root / "token"
        self.sessions, self.answer = [], "ok"
        for target in (patch.object(trellis.subprocess, "run", self.rclone), patch.object(colab, "run_notebook", self.notebook)):
            target.start()
            self.addCleanup(target.stop)
        self.a = self.asset(self.project("Forge")[1])
        self.b = self.asset(self.project("Ruines")[1], color="blue")

    offline = ()  # les calculs que Drive refuse de supprimer

    def rclone(self, command, input=None, **_):
        verb, *paths = command[1:]
        folder = self.drive / paths[-1].removeprefix(trellis.DRIVE + "/")
        if verb == "lsjson":
            if not folder.is_dir():
                return SimpleNamespace(returncode=3, stdout="", stderr="directory not found")
            files = [{"Path": str(path.relative_to(folder)), "Size": path.stat().st_size} for path in folder.rglob("*") if path.is_file()]
            return SimpleNamespace(returncode=0, stdout=json.dumps(files))
        if verb == "purge":
            if folder.name in self.offline:
                return SimpleNamespace(returncode=1)
            shutil.rmtree(folder)
            return SimpleNamespace(returncode=0)
        paths = [self.drive / path.removeprefix(trellis.DRIVE + "/") if path.startswith(trellis.DRIVE) else Path(path) for path in paths]
        paths[-1].parent.mkdir(parents=True, exist_ok=True)
        if verb == "rcat":
            paths[0].write_text(input)
        elif verb == "copyto":
            shutil.copyfile(*paths)
        elif paths[0].is_dir():
            shutil.copytree(*paths, dirs_exist_ok=True)
        return SimpleNamespace(returncode=0)

    def notebook(self, notebook, uploads, drive_check, variables, gpus):
        """Même contrat que colab_trellis2.ipynb."""
        self.sessions.append((gpus, variables["ONLY_ASSETS"]))
        for key in variables["ONLY_ASSETS"]:
            job = json.loads((self.drive / "inbox" / key / "job.json").read_text())
            self.assertEqual(job["asset_slug"], key)
            self.give(key, (self.drive / "inbox" / key / job["hero_image"]).read_bytes(), self.answer, job["targets"]["trellis2"]["texture_size"])

    def give(self, key, content, status, texture=0):
        folder = self.drive / "outbox" / key / "trellis2_1024"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "raw.glb").write_bytes(content)
        if status:
            (folder / "result.json").write_text(json.dumps({"asset_slug": key, "status": status, "texture_size": texture}))

    def raw(self, asset):
        return trellis.raw_glb(asset).read_bytes()

    def test_homonymes(self):
        """Deux « Coffre », et un ancien résultat du même nom sur Drive : chacun reçoit le sien."""
        self.give("coffre", b"ancien", "ok")
        settings.write(self.b, {"texture": "1024", "gpu": "A100"})
        trellis.run([self.a, self.b])
        for asset in (self.a, self.b):
            self.assertEqual(self.raw(asset), (asset / "hero_cut.png").read_bytes())
        self.assertEqual([gpus for gpus, _ in self.sessions], [["A100"], ["L4", "A100"]])  # une session par préférence de GPU
        self.assertEqual(load_json(trellis.raw_glb(self.b).with_name("result.json"))["texture_size"], 1024)

    def test_reprise_et_retour_tardif(self):
        with patch.object(colab, "run_notebook", side_effect=RuntimeError("coupé")), self.assertRaises(RuntimeError):
            trellis.run([self.a])
        first = load_json(self.a / "drive.json")["key"]
        self.give(first, b"partiel", None)  # result.json pas encore écrit
        trellis._pull(self.a, first)
        self.assertFalse(trellis.done(self.a))
        self.give(first, b"complet", "ok")
        trellis.run([self.a])  # le notebook avait fini seul : rien à recalculer
        self.assertEqual((self.raw(self.a), self.sessions), (b"complet", []))

        pipeline.reset(self.a, 1)  # recommencer : la clé part avec l'ancien brut
        trellis.run([self.a])
        second = load_json(self.a / "drive.json")["key"]
        self.assertNotEqual(first, second)
        self.assertNotEqual(self.raw(self.a), b"complet")

    def test_nettoyage(self):
        """Seuls les calculs reconnus, finis et à ce projet seul sont supprimés, et seulement ceux demandés."""
        [forge, ruins] = projects.roots()
        kept = lambda project=forge, busy=set(): {one["key"]: one["kept"] for one in storage.remote(project, busy)["items"]}
        self.assertEqual(storage.remote(forge, set()), {"items": [], "others": 0})
        self.give("coffre", b"ancien", "ok")  # un homonyme d'avant les clés
        trellis.run([self.a, self.b])
        first = load_json(self.a / "drive.json")["key"]
        self.assertEqual((kept(), storage.remote(forge, set())["others"]), ({first: None}, 2))
        self.assertEqual(kept(busy={self.a.name}), {first: "calcul en cours ou en file"})

        pipeline.reset(self.a, 1)
        with patch.object(colab, "run_notebook", side_effect=RuntimeError("coupé")), self.assertRaises(RuntimeError):
            trellis.run([self.a])
        second = load_json(self.a / "drive.json")["key"]
        self.give(second, b"tardif", "ok")  # le calcul annulé a fini quand même
        self.assertEqual(kept(), {first: None, second: "résultat pas encore récupéré"})
        twin = projects.roots()[ruins] / "objets" / self.a.name
        shutil.copytree(self.a, twin)
        self.assertEqual(set(kept().values()), {"partagé avec un autre projet"})
        shutil.rmtree(twin)

        # Supprimé de ce disque, l'objet laisse de quoi retrouver ses calculs. Une panne dit ce qui reste.
        storage.purge_archives(self.a)
        self.assertEqual(kept(), {first: None, second: "résultat pas encore récupéré"})
        projects.trash(self.a)
        storage.empty_trash(projects.roots()[forge])
        self.assertEqual(kept(), {first: None, second: None})
        self.offline = (second,)
        others = load_json(self.b / "drive.json")["key"]
        with self.assertRaisesRegex(RuntimeError, "réessaie"):
            storage.clean_drive(forge, [first, second, others, "coffre"], set())
        self.assertEqual(kept(), {second: None})
        self.offline = ()
        storage.clean_drive(forge, [second], set())
        self.assertEqual({path.name for path in (self.drive / "outbox").iterdir()}, {"coffre", others})
        with patch.object(trellis.subprocess, "run", return_value=SimpleNamespace(returncode=1, stderr="pas de réseau")), self.assertRaisesRegex(RuntimeError, "pas de réseau"):
            storage.remote(forge, set())

    def test_changement_avant_le_calcul(self):
        first = trellis._key(self.a)
        settings.write(self.a, {"faces": 5000})
        second = trellis._key(self.a)
        Image.new("RGBA", (8, 8), "green").save(self.a / "hero_cut.png")
        third = trellis._key(self.a)
        self.assertEqual(len({first, second, third}), 3)
        self.assertEqual(load_json(self.a / "drive.json")["former"], [first, second])
        self.assertEqual(trellis._key(self.a), third)

    def test_resultat_d_un_autre_calcul(self):
        key = trellis._key(self.a)
        self.give(key, b"autre", "ok")
        result = self.drive / "outbox" / key / "trellis2_1024" / "result.json"
        result.write_text(result.read_text().replace(key, "coffre"))
        trellis._pull(self.a, key)
        self.assertFalse(trellis.done(self.a))

    def test_echec_du_notebook(self):
        self.answer = "error"
        trellis.run([self.a])
        self.assertFalse(trellis.done(self.a))
        self.assertEqual(load_json(self.a / "trellis/trellis2_1024/result.json")["status"], "error")
        self.answer = "ok"
        trellis.run([self.a])
        self.assertTrue(trellis.done(self.a))


# Un faux trellis.cpp : une grille plate de 101 points de côté, en deux couches presque confondues, comme une paroi mince.
FAKE_TRELLIS = """#!{python}
import sys
from pathlib import Path
sys.path.insert(0, {code!r})
import numpy as np
from services import trellis_local
image, out = map(Path, sys.argv[1:3])
with Path(__file__).with_name("demande").open("a") as file:
    print(" ".join(sys.argv[3:]), file=file)
if (image.parent / "carte_pleine").exists():
    sys.exit("ggml_backend_cuda_buffer_type_alloc_buffer: failed to allocate CUDA0 buffer")
if (image.parent / "panne").exists():
    sys.exit("autre chose")
x, y = np.meshgrid(np.linspace(0, 1, 101), np.linspace(0, 1, 101))
layer = np.stack([x.ravel(), y.ravel(), 0 * x.ravel()], 1)
corner = (np.arange(100)[:, None] * 101 + np.arange(100)).ravel()
faces = np.concatenate([np.stack([corner, corner + 1, corner + 101], 1), np.stack([corner + 1, corner + 102, corner + 101], 1)])
trellis_local._write(out, np.concatenate([layer, layer + [0, 0, 0.0001]]), np.concatenate([faces, faces + len(layer)]))
"""


class BrutLocal(Base):
    """Le brut calculé sur cette machine, avec un faux programme."""

    def setUp(self):
        super().setUp()
        config.TRELLIS_CLI, config.TRELLIS_WEIGHTS = self.root / "trellis" / "v" / "trellis-cli", self.root / "trellis" / "poids"
        config.PIXAL3D_WEIGHTS = self.root / "trellis" / "poids_pixal3d"
        config.TRELLIS_WEIGHTS.mkdir(parents=True)
        config.TRELLIS_CLI.parent.mkdir()
        config.TRELLIS_CLI.write_text(FAKE_TRELLIS.format(python=sys.executable, code=str(config.CODE)))
        config.TRELLIS_CLI.chmod(0o755)
        config.TRELLIS_GRID = 20
        refused = patch.object(colab, "run_notebook", side_effect=AssertionError("Colab"))
        refused.start()
        self.addCleanup(refused.stop)
        self.a = self.asset(self.project("Forge")[1])
        settings.write(self.a, {"where": "local", "quality": "512"})

    def test_calcul(self):
        self.assertEqual(self.seen(slug=self.a.name)["asset"]["steps"][1]["tasks"], ["TRELLIS.2", "Allègement"])
        trellis.run([self.a])
        raw = trellis.raw_glb(self.a)
        trellis.check_import(raw.read_bytes())
        points, faces = trellis_local._read(raw)
        self.assertEqual((len(points), len(faces)), (21 * 21, 2 * 20 * 20))  # les deux couches n'en font plus qu'une
        self.assertEqual([round(float(size), 1) for size in points.max(0) - points.min(0)], [1, 1, 0])
        self.assertEqual({path.name for path in raw.parent.iterdir()}, {"raw.glb", "result.json"})
        self.assertFalse((self.a / "trellis.tmp").exists() or (self.a / "drive.json").exists())
        self.assertIn("--res 512 ", config.TRELLIS_CLI.with_name("demande").read_text())
        settings.write(self.a, {"where": "colab"})  # pour la prochaine fois : ce brut-ci vient toujours d'ici
        step = self.seen(slug=self.a.name)["asset"]["steps"][1]
        self.assertEqual((step["status"], step["tasks"], step["summary"]), ("done", ["TRELLIS.2", "Allègement"], "TRELLIS.2 · 800 faces"))

    def test_pixal3d(self):
        """TRELLIS.2 donne d'abord l'angle de vue ; Pixal3D calcule avec, et son brut est redressé."""
        settings.write(self.a, {"raw": "Pixal3D", "quality": "1024_cascade"})
        with self.assertRaisesRegex(RuntimeError, "Pixal3D n'est pas installé"):
            trellis.run([self.a])
        self.assertFalse(config.TRELLIS_CLI.with_name("demande").exists())  # rien n'a été calculé pour rien
        config.PIXAL3D_WEIGHTS.mkdir()
        self.assertEqual(self.seen(slug=self.a.name)["asset"]["steps"][1]["tasks"], ["Angle de vue", "Pixal3D", "Redressement"])
        with patch.object(camera, "find", return_value=(21.456, np.eye(3), 0.95)), patch.object(trellis_local.Image, "open"):
            trellis.run([self.a])
        first, second = config.TRELLIS_CLI.with_name("demande").read_text().splitlines()
        self.assertIn("--res 512 ", first)
        self.assertNotIn("--fov", first)
        self.assertRegex(second, "poids_pixal3d --res 1024 .*--model pixal3d --fov 21.46$")
        settings.write(self.a, {"raw": "TRELLIS.2"})  # pour la prochaine fois : ce brut-ci vient toujours de Pixal3D
        step = self.seen(slug=self.a.name)["asset"]["steps"][1]
        self.assertEqual((step["tasks"][1], step["summary"]), ("Pixal3D", "Pixal3D · 800 faces"))
        self.assertEqual(load_json(trellis.raw_glb(self.a).with_name("result.json"))["fov"], 21.5)

    def test_camera(self):
        """L'angle d'où un objet est vu se retrouve, et le même objet sorti de travers est remis droit."""
        points, faces = [], []
        for low, high in (((0, 0, 0), (1, 0.3, 0.5)), ((0, 0.3, 0), (0.3, 0.9, 0.2)), ((0.7, 0, 0.5), (0.9, 0.2, 1.1))):
            corners = [[(low, high)[bit >> axis & 1][axis] for axis in range(3)] for bit in range(8)]
            sides = ((0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5))
            faces += [[len(points) + side[i] for i in turn] for side in sides for turn in ((0, 1, 2), (0, 2, 3))]
            points += corners
        points, faces, pose = np.array(points, float), np.array(faces), (35, 25, 0, np.log(25))
        cloud, normals = camera._sample(points, faces)
        pixel, near = camera._project(pose, cloud, 256)
        order, image = np.argsort(near), np.zeros((256 * 256, 4), np.uint8)
        light = 90 + 60 * normals @ camera._rotation(pose).T @ (0.3, 0.5, 0.8)
        image[pixel[order]] = np.column_stack([light, light, light, np.full(len(light), 255)])[order]
        fov, rotation, overlap = camera.find(points, faces, Image.fromarray(image.reshape(256, 256, 4)))
        off = lambda one, two: np.degrees(np.arccos(np.clip((np.trace(one.T @ two) - 1) / 2, -1, 1)))
        self.assertLess(off(rotation, camera._rotation(pose)), 2)
        self.assertLess(abs(fov - 25), 5)
        self.assertGreater(overlap, 0.94)
        tilt = Rotation.from_euler("xyz", (3, -2, 2), degrees=True).as_matrix()
        seen = camera._upright(points) @ (rotation @ tilt).T * 1.7
        fixed = camera.straighten(np.stack([seen[:, 0], seen[:, 2], -seen[:, 1]], 1), faces, rotation, (points, faces))
        np.testing.assert_allclose((fixed - fixed.mean(0)) / 1.7, points - points.mean(0), atol=0.02)

    def test_echecs(self):
        """L'objet reste à reprendre, sans rien laisser de lourd, et le message dit quoi faire."""
        for file, message in (("carte_pleine", "pas assez de mémoire"), ("panne", "a échoué")):
            (self.a / file).touch()
            with self.assertRaisesRegex(RuntimeError, message):
                trellis.run([self.a])
            (self.a / file).unlink()
            self.assertFalse(trellis.done(self.a) or (self.a / "trellis.tmp").exists())
        self.assertEqual(live(self.a, self.queue), (1, "ready"))  # jamais mis en file
        projects.update(self.a, run=1)
        self.assertEqual(live(self.a, self.queue), (1, "stopped"))
        config.TRELLIS_CLI.unlink()
        with self.assertRaisesRegex(RuntimeError, "pas installé"):
            trellis.run([self.a])

    def test_outil(self):
        """La carte de cette machine est aussi celle du détourage ; Colab n'est demandé que par ceux qui l'ont choisi."""
        self.assertEqual(pipeline.tool(self.a), "GPU local")
        settings.write(self.a, {"where": "colab"})
        self.assertEqual(pipeline.tool(self.a), "Colab")
        with self.assertRaises(ValueError):
            settings.write(self.a, {"where": "ailleurs"})
        settings.started(self.a, "trellis")
        self.assertEqual(settings.used(self.a)["where"], "colab")
        projects.update(self.a, used={"TRELLIS": config.TRELLIS})  # un brut d'avant ce réglage
        self.assertEqual(settings.used(self.a)["where"], "colab")


class Migration(Base):
    def setUp(self):
        super().setUp()
        self.old = self.root / "assets"
        robot, hand = self.old / "robot_guerrier", self.old / "essai"
        for folder in (robot / "proposals", robot / "refs", robot / "archives" / "vide", robot / "rebuild", hand / "trellis" / "trellis2_1024", self.old / "vide"):
            folder.mkdir(parents=True)
        save_json({"subject": "robot  guerrier", "proposals": 2, "series": 2, "image_model": "Nano Banana 2.1", "chosen": 3}, robot / "request.json")
        (robot / "ideas.json").write_text(json.dumps([{"title": str(n)} for n in range(1, 5)]))
        for name in ("proposals/01.png", "proposals/03.png", "hero.png", "hero_cut.png", "refs/01.png", "refs/02.jpg"):
            Image.new("RGB", (4, 4), "red").save(robot / name)
        (robot / "inconnu.txt").write_text("à garder")
        (robot / "rebuild" / "lien").symlink_to("../hero.png")
        Image.new("RGBA", (4, 4)).save(hand / "hero_cut.png")
        (hand / "trellis/trellis2_1024/raw.glb").write_text("brut")
        (self.old / "seul.txt").write_text("x")
        self.target = self.root / "Projets 3D" / "Mes objets d'été"

    def test_migration(self):
        before = {path: (path.lstat().st_mtime_ns, projects._print(path)) for path in self.old.rglob("*")}
        self.assertEqual({p.name for p in migrate.inventory(self.old)[1]}, {"vide", "seul.txt"})
        root = migrate.migrate(self.old, self.target)
        self.assertEqual({path: (path.lstat().st_mtime_ns, projects._print(path)) for path in self.old.rglob("*")}, before)
        self.assertEqual([p.name for p in root.parent.iterdir()], [root.name])

        robot, hand = sorted(projects.assets_in(root), key=lambda a: card(a)["title"], reverse=True)
        self.assertEqual((card(robot)["title"], card(robot)["description"], card(robot)["origin"]["slug"]), ("Robot guerrier", "robot  guerrier", "robot_guerrier"))
        self.assertEqual((robot / "inconnu.txt").read_text(), "à garder")
        self.assertTrue((robot / "archives" / "vide").is_dir())
        self.assertEqual(settings.of(robot)["model"], "Nano Banana 2.1")
        shown = self.seen(slug=robot.name)["asset"]
        self.assertEqual((shown["run"]["hero"], shown["run"]["agent"], shown["thumb"]), (3, None, "p3"))
        self.assertEqual([(h["number"], h["series"]) for h in shown["heroes"]], [(1, 1), (3, 2)])
        self.assertEqual(len(shown["references"]), 2)
        self.assertEqual([s["status"] for s in shown["steps"]], ["done", "ready", "blocked", "blocked"])
        shown = self.seen(slug=hand.name)["asset"]
        self.assertEqual((shown["name"], [s["status"] for s in shown["steps"]]), ("Essai", ["done", "done", "ready", "blocked"]))
        self.assertFalse((robot / "drive.json").exists())  # aucun ancien résultat de Drive n'est rattaché par son nom

    def test_echec(self):
        """Copie différente ou disque plein : ni projet, ni reste, ni changement de l'original."""
        real = shutil.copytree

        def damaged(source, target, *args, **options):  # copytree s'appelle elle-même pour les sous-dossiers
            real(source, target, *args, **options)
            (Path(target) / "hero_cut.png").write_text("abîmé")

        with patch.object(migrate.shutil, "copytree", damaged), self.assertRaisesRegex(RuntimeError, "diffère"):
            migrate.migrate(self.old, self.target)
        with patch.object(migrate.shutil, "disk_usage", return_value=SimpleNamespace(free=10)), self.assertRaisesRegex(ValueError, "Go"):
            migrate.migrate(self.old, self.target)
        self.assertEqual(list(self.target.parent.iterdir()), [])
        self.assertFalse(config.PROJECTS_FILE.exists())
        for wrong in (self.old, self.old / "dedans", self.root):
            with self.assertRaises(ValueError):
                migrate.migrate(self.old, wrong)
