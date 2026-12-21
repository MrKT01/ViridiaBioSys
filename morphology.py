"""Análisis morfológico visual y memoria de ejemplos etiquetados de ViridiaBioSys.

Las métricas son descriptores visuales aproximados, no diagnóstico taxonómico ni
mediciones anatómicas histológicas. El clasificador compara ejemplos aportados
por el usuario; no afirma que el LLM se haya entrenado.
"""
import os
import threading
from data import clean_query, new_id, normalize_key, now_iso
from memory import _atomic_write, _load
import config

MAX_IMAGE_BYTES = 4 * 1024 * 1024
MAX_PIXELS = 20_000_000
ORGANS = {"auto", "leaf", "flower", "fruit", "bark", "root", "stem", "seed", "other"}

class MorphologyError(ValueError):
    pass

def extract_features(raw, organ="auto"):
    if not isinstance(raw, (bytes, bytearray)) or not raw or len(raw) > MAX_IMAGE_BYTES:
        raise MorphologyError("La imagen está vacía o supera 4 MB.")
    if organ not in ORGANS:
        raise MorphologyError("Órgano no válido.")
    try:
        try:
            from PIL import Image, ImageStat, ImageFilter, ImageOps, UnidentifiedImageError
        except ImportError:
            raise MorphologyError("Falta Pillow. Instálalo con: pip install Pillow")
        import io
        with Image.open(io.BytesIO(raw)) as src:
            if src.width * src.height > MAX_PIXELS:
                raise MorphologyError("La imagen supera el límite de 20 megapíxeles.")
            im = ImageOps.exif_transpose(src).convert("RGB")
            width, height = im.size
            im.thumbnail((256, 256))
            pix = list(im.get_flattened_data() if hasattr(im, "get_flattened_data") else im.getdata())
    except MorphologyError:
        raise
    except (UnidentifiedImageError, OSError, ValueError):
        raise MorphologyError("No se pudo leer la imagen. Usa JPEG, PNG o WEBP.")
    n = max(1, len(pix))
    greens, sats, brightness = [], [], []
    green_mask = []
    rsum = gsum = bsum = 0
    for r, g, b in pix:
        rsum += r; gsum += g; bsum += b
        mx, mn = max(r, g, b), min(r, g, b)
        sat = (mx - mn) / max(1, mx)
        # Heurística RGB: no identifica clorofila; estima píxeles verdosos.
        is_green = g > r * 1.08 and g > b * 1.03 and g > 45
        green_mask.append(is_green)
        if is_green: greens.append(1)
        sats.append(sat); brightness.append(mx / 255)
    gw = im.width; gh = im.height
    coords = [(i % gw, i // gw) for i, v in enumerate(green_mask) if v]
    if coords:
        xs = [p[0] for p in coords]; ys = [p[1] for p in coords]
        x0,x1,y0,y1 = min(xs),max(xs),min(ys),max(ys)
        bbox_w=max(1,x1-x0+1); bbox_h=max(1,y1-y0+1)
        bbox_ratio=bbox_w/bbox_h
        bbox_fill=len(coords)/(bbox_w*bbox_h)
        # Perímetro digital aproximado de la máscara verdosa.
        perimeter=0
        for x,y in coords:
            idx=y*gw+x
            if x==0 or not green_mask[idx-1]: perimeter+=1
            if x==gw-1 or not green_mask[idx+1]: perimeter+=1
            if y==0 or not green_mask[idx-gw]: perimeter+=1
            if y==gh-1 or not green_mask[idx+gw]: perimeter+=1
        circularity=min(1.0, (4*3.14159265*len(coords)/(perimeter*perimeter)) if perimeter else 0)
        bbox_area=bbox_w*bbox_h
        center_x=((x0+x1)/2)/max(1,gw-1)
        center_y=((y0+y1)/2)/max(1,gh-1)
    else:
        bbox_ratio=bbox_fill=circularity=center_x=center_y=0.0
    # Densidad de cambios locales: textura/bordes globales, no nervaduras identificadas.
    gray=im.convert('L')
    edges=gray.filter(ImageFilter.FIND_EDGES)
    edge_mean=ImageStat.Stat(edges).mean[0]/255
    features={
        "green_pixel_ratio": round(len(greens)/n,5),
        "mean_red": round(rsum/n/255,5), "mean_green": round(gsum/n/255,5),
        "mean_blue": round(bsum/n/255,5), "mean_saturation": round(sum(sats)/n,5),
        "mean_brightness": round(sum(brightness)/n,5),
        "green_bbox_aspect_ratio": round(min(10,bbox_ratio),5),
        "green_bbox_fill": round(bbox_fill,5), "green_shape_circularity": round(circularity,5),
        "green_center_x": round(center_x,5), "green_center_y": round(center_y,5),
        "edge_density": round(edge_mean,5),
        "image_aspect_ratio": round(width/max(1,height),5),
        "image_width": width, "image_height": height,
    }
    notes=["Descriptores de color, geometría y textura calculados sobre la fotografía.",
           "La máscara verde es una aproximación RGB; puede fallar con iluminación, fondos o plantas no verdes.",
           "Densidad de bordes no equivale a conteo de nervaduras ni a anatomía microscópica."]
    return {"organ":organ,"features":features,"notes":notes,"created_at":now_iso()}

class MorphologyStore:
    def __init__(self, path=None, image_dir=None):
        self.path=path or os.path.join(config.DB_DIR,"morphology.json")
        self.image_dir=image_dir or os.path.join(config.DB_DIR,"morphology_images")
        self.lock=threading.RLock()
        self.data,_=_load(self.path,{"analyses":{},"samples":{}})
        self.data.setdefault("analyses",{}); self.data.setdefault("samples",{}); self.data.setdefault("feedback",[])
    def _save(self): _atomic_write(self.path,self.data)
    def analyze(self, raw, organ="auto"):
        result=extract_features(raw,organ)
        aid=new_id("mor")
        os.makedirs(self.image_dir,exist_ok=True)
        fname=aid+".jpg"
        self._store_jpeg(raw, fname)
        with self.lock:
            self.data["analyses"][aid]={"id":aid,**result,"label":None,"file":fname}
            self._save()
            result["id"]=aid
        result["matches"]=self.classify(result["features"],organ)
        return result
    def add_sample(self, species, raw, organ="auto", note=""):
        ok,sp,err=clean_query(species)
        if not ok: raise MorphologyError(err)
        result=extract_features(raw,organ)
        sid=new_id("mos")
        os.makedirs(self.image_dir,exist_ok=True)
        # Store only validated image formats; PIL re-encodes to JPEG to avoid extension spoofing.
        fname=sid+".jpg"
        self._store_jpeg(raw, fname)
        item={"id":sid,"species":sp,"key":normalize_key(sp),"organ":organ,"features":result["features"],"file":fname,
              "note":str(note or "")[:500],"created_at":now_iso(),"source":"user_labeled_photo"}
        with self.lock:
            self.data["samples"][sid]=item; self._save()
        return self.public_sample(item)
    def _store_jpeg(self, raw, fname):
        try:
            from PIL import Image
            import io
        except ImportError:
            raise MorphologyError("Falta Pillow. Instálalo con: pip install Pillow")
        try:
            with Image.open(io.BytesIO(raw)) as src:
                im=src.convert("RGB")
                im.thumbnail((1600,1600))
                tmp=os.path.join(self.image_dir,fname+".tmp")
                im.save(tmp,format="JPEG",quality=88,optimize=True)
                os.replace(tmp,os.path.join(self.image_dir,fname))
        except Exception:
            raise MorphologyError("No se pudo conservar la fotografía del análisis.")

    def correct_analysis(self, analysis_id, corrected_species, note=""):
        ok, species, err=clean_query(corrected_species)
        if not ok: raise MorphologyError(err)
        with self.lock:
            analysis=self.data["analyses"].get(str(analysis_id))
        if not analysis: raise MorphologyError("El análisis ya no existe o expiró.")
        fname=analysis.get("file", "")
        import re
        if not re.fullmatch(r"mor_[0-9a-f]{12}\.jpg", fname):
            raise MorphologyError("No se encontró la fotografía original del análisis.")
        path=os.path.join(self.image_dir,fname)
        if not os.path.isfile(path): raise MorphologyError("La fotografía original no está disponible.")
        with open(path,"rb") as f: raw=f.read(MAX_IMAGE_BYTES+1)
        sample=self.add_sample(species,raw,analysis.get("organ","auto"),"Corrección del usuario: "+str(note or "")[:350])
        with self.lock:
            self.data["analyses"][str(analysis_id)]["label"]=species
            self.data["feedback"].append({"analysis_id":str(analysis_id),"corrected_species":species,"note":str(note or "")[:500],"created_at":now_iso()})
            self._save()
        return {"sample":sample,"feedback_count":len(self.data["feedback"]),"message":"Corrección guardada como ejemplo etiquetado. Se usará en comparaciones futuras; no modifica los pesos de un LLM."}

    @staticmethod
    def public_sample(item):
        return {k:v for k,v in item.items() if k!="features" and k!="file"}
    def classify(self, features, organ="auto", limit=5):
        # Distancia normalizada y transparente: no es un modelo profundo ni probabilidad calibrada.
        keys=("green_pixel_ratio","mean_red","mean_green","mean_blue","mean_saturation","mean_brightness",
              "green_bbox_aspect_ratio","green_bbox_fill","green_shape_circularity","edge_density","image_aspect_ratio")
        with self.lock: samples=list(self.data["samples"].values())
        by_label={}
        for s in samples:
            if organ not in ("auto",s.get("organ"),"other") and s.get("organ") not in ("auto","other"): continue
            dist=sum(((float(features.get(k,0))-float(s["features"].get(k,0)))/(2.0 if k=="green_bbox_aspect_ratio" else 1.0))**2 for k in keys)/len(keys)
            by_label.setdefault(s["key"],{"species":s["species"],"distances":[]})["distances"].append(dist)
        ranked=[]
        for v in by_label.values():
            d=sum(v["distances"])/len(v["distances"])
            ranked.append({"species":v["species"],"distance":round(d,5),"similarity":round(1/(1+d),4),"examples":len(v["distances"])})
        return sorted(ranked,key=lambda x:x["distance"])[:max(1,min(int(limit),10))]
    def list_samples(self, term=""):
        t=normalize_key(term)
        with self.lock: items=list(self.data["samples"].values())
        return [self.public_sample(s) for s in sorted(items,key=lambda x:x["created_at"],reverse=True) if not t or t in s["key"]]
    def image_path(self, sid):
        import re
        if not re.fullmatch(r"mos_[0-9a-f]{12}",sid or ""): return None
        with self.lock: s=self.data["samples"].get(sid)
        p=os.path.join(self.image_dir,s["file"]) if s else None
        return p if p and os.path.isfile(p) else None
