# Caméra du héros : script d'essai

Brouillon à reprendre pour l'amélioration « Caler la caméra du héros par script » (`notes/ameliorations.md`), puis à supprimer. Il n'est pas branché à la pipeline.

## Le script

Brouillon qui a donné les mesures de la liste, copié tel quel. Il prend le dossier d'un objet et un fichier de sortie `.npy`. Résultats contrôlés dans Blender avec `check._difference` : 0,966 (vaisseau mère), 0,958 (croiseur), 0,949 (robot).

```python
"""Cale la camera du heros sur le brut par optimisation de silhouette seule (aucune IA). usage: cam.py <objet>"""
import sys, json, struct, time, glob
import numpy as np
from PIL import Image
from scipy.optimize import minimize
from scipy.ndimage import binary_closing, distance_transform_edt
from pathlib import Path
A=Path(sys.argv[1]); R=256
def load(p):
    b=open(p,'rb').read(); n=struct.unpack('<I',b[12:16])[0]; j=json.loads(b[20:20+n]); o=20+n+8
    V=[];T=[];off=0
    for m in j['meshes']:
        for pr in m['primitives']:
            def acc(i,dt,c):
                a=j['accessors'][i]; v=j['bufferViews'][a['bufferView']]; s=o+v.get('byteOffset',0)+a.get('byteOffset',0)
                return np.frombuffer(b,dt,a['count']*c,s).reshape(-1,c)
            v=acc(pr['attributes']['POSITION'],'<f4',3); a=j['accessors'][pr['indices']]
            t=acc(pr['indices'],{5125:'<u4',5123:'<u2'}[a['componentType']],1).reshape(-1,3).astype(int)
            V.append(v);T.append(t+off);off+=len(v)
    return np.concatenate(V),np.concatenate(T)
V,T=load(glob.glob(f'{A}/trellis/*/raw.glb')[0])
V=np.c_[V[:,0],-V[:,2],V[:,1]].astype(float)   # glTF Y haut -> Blender Z haut
turn=np.radians(json.load(open(A/'views/cameras.json'))['turn']); c,s=np.cos(turn),np.sin(turn); V=V@np.array([[c,-s,0],[s,c,0],[0,0,1]]).T
ctr=(V.max(0)+V.min(0))/2; V-=ctr
rng=np.random.default_rng(0); a,b_,c_=(V[T[:,i]] for i in range(3)); ar=np.linalg.norm(np.cross(b_-a,c_-a),axis=1)
def sample(n):
    k=rng.choice(len(T),n,p=ar/ar.sum()); u,v=rng.random(n),rng.random(n); f=u+v>1; u[f],v[f]=1-u[f],1-v[f]
    return a[k]+(b_[k]-a[k])*u[:,None]+(c_[k]-a[k])*v[:,None]
im=Image.open(A/'hero_cut.png').convert('RGBA').getchannel('A')
def tgt(r): return np.asarray(im.resize((r,r),Image.BILINEAR))>127
def mask(q,P,r):
    az,el,roll,ld,lf,cx,cy=q; d=np.exp(ld); f=np.exp(lf)
    toc=np.array([np.sin(az)*np.cos(el),-np.cos(az)*np.cos(el),np.sin(el)]); right=np.array([np.cos(az),np.sin(az),0]); up=np.cross(toc,right)
    X=P@right; Y=P@up; Z=d-P@toc; cr,sr=np.cos(roll),np.sin(roll)
    s=f*d/np.maximum(Z,.05); x=(X*cr-Y*sr)*s+cx; y=(X*sr+Y*cr)*s+cy
    i=((x+.5)*r).astype(int); k=((.5-y)*r).astype(int); ok=(i>=0)&(i<r)&(k>=0)&(k<r)
    m=np.zeros((r,r),bool); m[k[ok],i[ok]]=True
    return binary_closing(np.pad(m,3),iterations=1)[3:-3,3:-3]
def iou(m,t): return (m&t).sum()/(m|t).sum()
t0=time.time()
def fit_box(q,P,r,t):   # echelle et centre deduits des boites
    q=q.copy()
    for _ in range(3):
        m=mask(q,P,r); 
        if not m.any(): return q
        bb=lambda M:(lambda ys,xs:(xs.min(),xs.max(),ys.min(),ys.max()))(*np.nonzero(M))
        x0,x1,y0,y1=bb(m);X0,X1,Y0,Y1=bb(t)
        q[4]+=np.log(max(X1-X0,1)/max(x1-x0,1))
        m=mask(q,P,r)
        if not m.any(): return q
        x0,x1,y0,y1=bb(m); q[5]+=((X0+X1)-(x0+x1))/2/r; q[6]-=((Y0+Y1)-(y0+y1))/2/r
    return q
P=sample(15000); r=96; t=tgt(r); c0=[]
for az in np.radians(np.arange(-180,180,10)):
    for el in np.radians([0,12,24,36]):
        q=fit_box(np.array([az,el,0,np.log(3.),np.log(.6),0,0]),P,r,t); c0.append((iou(mask(q,P,r),t),q))
c0.sort(key=lambda z:-z[0]); print('grille',round(time.time()-t0,1),'s',[ (round(i,3),round(np.degrees(q[0]))) for i,q in c0[:5]])
sc=np.array([.15,.1,.05,.3,.05,.02,.02])
def refine(q,n,r,it,k=1.):
    P=sample(n); t=tgt(r); dt=distance_transform_edt(~t)+distance_transform_edt(t)
    def cost(u):
        m=mask(q+u*sc*k,P,r); return 1-iou(m,t)+ .0005*dt[m^t].mean() if m.any() else 2
    z=minimize(cost,np.zeros(7),method='Nelder-Mead',options=dict(initial_simplex=np.vstack([np.zeros(7),np.eye(7)]),maxiter=it,xatol=1e-3,fatol=1e-5)); return q+z.x*sc*k
best=[]
for _,q in c0[:4]:
    q=refine(q,40000,160,250); best.append((iou(mask(q,sample(40000),160),tgt(160)),q))
best.sort(key=lambda z:-z[0]); q=best[0][1]
for k in (.5,.25): q=refine(q,250000,384,200,k)
P=sample(2500000); print('IoU a 1024 px :',round(iou(mask(q,P,1024),tgt(1024)),4),'| az',round(np.degrees(q[0]),1),'el',round(np.degrees(q[1]),1),'roulis',round(np.degrees(q[2]),1),'dist',round(np.exp(q[3]),2),'| temps',round(time.time()-t0,1),'s')
np.save(sys.argv[2],np.r_[q,ctr])
```

## La même caméra dans Blender

Conversion vérifiée. À reprendre dans `blender_scripts/scene.py`. `q` : le contenu du fichier `.npy`.

```python
az,el,roll,ld,lf,cx,cy,*c=np.load(npy); d=float(np.exp(ld)); f=float(np.exp(lf))
toc=Vector((np.sin(az)*np.cos(el),-np.cos(az)*np.cos(el),np.sin(el))); r=Vector((np.cos(az),np.sin(az),0)); u=toc.cross(r)
# l'objet tourne de +roll dans l'image : la camera tourne de -roll
r2=r*np.cos(roll)-u*np.sin(roll); u2=r*np.sin(roll)+u*np.cos(roll)
cam.matrix_world=Matrix.Translation(Vector([float(x) for x in c])+toc*d)@Matrix((r2,u2,toc)).transposed().to_4x4()
cam.data.sensor_width=36; cam.data.lens=f*d*36; cam.data.shift_x=-cx; cam.data.shift_y=-cy; cam.data.clip_start=.01
```
