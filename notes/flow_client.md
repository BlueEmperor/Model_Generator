# Client Google Flow : à garder / à retirer

Les anciens scripts sont dans ../Model_Generator/flow_2d/ (chrome_cdp.py, flow_client.py), et une copie a été envoyée le 2026-12-21. À réécrire après avoir réétudié l'interface Flow avec le navigateur intégré. Voir notes/decisions.md.

À GARDER (savoir durement acquis) :
- Chrome dédié : `--remote-debugging-port=9222 --user-data-dir=~/.chrome-flow-profile --no-startup-window`, plus `--disable-backgrounding-occluded-windows --disable-renderer-backgrounding --disable-background-timer-throttling`, plus `--ozone-platform=x11` si DISPLAY (Wayland ne redessine pas une fenêtre cachée).
- Onglet créé réduit via CDP `Target.createTarget {newWindow, background, windowState:minimized}` (--start-minimized ignoré sous Linux) ; `show_window` seulement pour une connexion ou un CAPTCHA.
- Jamais `locator.click()` (ramène la fenêtre devant) : `dispatch_event("click")`. Seule exception : le vrai clic pour ouvrir le sélecteur de fichiers.
- Le bouton Générer ignore un clic JS : `gen_btn.press("Enter")`.
- Éditeur ProseMirror : `keyboard.insert_text` ligne par ligne, avec Shift+Enter entre les lignes.
- Téléchargement en pleine résolution : URL FIFE avec le suffixe `=s0`, via `page.request.get`. RGBA conservé seulement si l'image a une vraie transparence.
- Import sous un nom de fichier basé sur un hash : une image déjà dans la bibliothèque n'est pas réimportée.
- Agent Flow : un seul message pour tout le lot, prompts gardés mot pour mot (build_agent_message). Choix du modèle par fin de libellé exacte (« Nano Banana 2 » ≠ « 2.1 »).
- Nouvelles images = tuiles avec l'icône `redo`, comparées à un instantané pris avant l'envoi ; grille virtuelle remontée en haut avant lecture.

À RETIRER :
- selectors.json et sa validation (REQUIRED_SELECTOR_KEYS, normalize/validate) → un dict de constantes dans flow.py.
- Le mode direct (ensure_direct_image_mode, bascule de l'agent) → garder seulement le mode Agent.
- La réutilisation des tuiles existantes (_local_to_tile_src, register_local_alias, _attach_from_existing_tile, normalize_tile_src) → toujours importer (le hash suffit à dédupliquer).
- La découverte CDP (variable d'env, DevToolsActivePort, Chrome principal, chaînes de repli) → seulement le profil dédié sur le port 9222.
- verify_ui_readonly, _merge_ref_images, les heuristiques d'accusé de réception après envoi, le JS heuristique _clear_prompt_box_references (préférer un projet Flow neuf par lot si possible).
- La boucle d'attente à stable_ticks → attendre N nouvelles tuiles et plus aucun chargement, avec un délai max.
