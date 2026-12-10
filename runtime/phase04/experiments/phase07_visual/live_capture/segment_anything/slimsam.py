"""Evaluation-only, offline SlimSAM challenger. Installed weights are verified,
and developer masks are consumed only after an automatic candidate is frozen.
"""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import numpy as np
from PIL import Image

REV = "5850ab45f587c112167512ffef949107115e26a0"
FILES = {
    "vision_encoder_quantized.onnx": "cce23c7b2e5d4f330932738fb67ba518e04b0d99ccdd1cccd22a7da4e01f2971",
    "prompt_encoder_mask_decoder_quantized.onnx": "cb90b279f549d2cab7fd6e20c38522438c65d84bdcca3d2a764cff7d857fdce2",
    "preprocessor_config.json": "225545a743c654e3c495ec6f545a0eaba57c8ba3fbbd8483b3cb1c0fc58db517",
}
def hash_file(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()

def input_tensor(image, config):
    w,h=image.size
    ratio=1024/max(w,h)
    W,H=int(w*ratio+.5),int(h*ratio+.5)
    pix=np.asarray(image.resize((W,H),Image.Resampling.BILINEAR),dtype=np.float32)/255.
    out=np.zeros((1,3,1024,1024),np.float32)
    out[0,:,:H,:W]=((pix-np.array(config["image_mean"],np.float32)) /
                   np.array(config["image_std"],np.float32)).transpose(2,0,1)
    return out, (W,H)

def choose_points(f, fields):
    """Spread seeds across the crown and across the face; no manual marks."""
    hair,skin,other,lock,alpha=(fields[k] for k in ("hair","skin","other","lock","alpha"))
    H,W=hair.shape
    y,x=np.mgrid[:H,:W]
    fx,fy,fw,fh=(f[k] for k in ("x","y","width","height"))
    crown=(y>=fy-1.2*fh)&(y<=fy+.2*fh)&(x>=fx-.62*fw)&(x<=fx+1.62*fw)
    hscore=np.where(crown&(hair>=.80)&(skin<.10)&(alpha>=.95),hair-other*.30,-1)
    sscore=np.where((y>=fy)&(y<=fy+.83*fh)&(x>=fx)&(x<=fx+fw)&(skin>=.82)&(hair<.2)&lock,skin,-1)
    outside=(y>=fy-.6*fh)&(y<=fy+.55*fh)&((x<fx-.62*fw)|(x>fx+1.52*fw))
    oscore=np.where(outside&(other>=.75)&(hair<.10),other,-1)
    def spread(scores,limit,r):
        indices=[]
        for _ in range(limit):
            j=np.argmax(scores); yy,xx=divmod(int(j),W)
            if scores[yy,xx]<0:break
            indices.append((xx,yy));scores[(x-xx)**2+(y-yy)**2<r*r]=-1
        return indices
    pos=spread(hscore,6,max(7,fw*.18));neg=spread(sscore,6,max(8,fw*.18))
    bg=spread(oscore,2,max(10,fw*.35))
    return pos,neg+bg

def normalize_logits(a,shape,orig):
    W,H=shape;w,h=orig
    big=Image.fromarray(np.asarray(a,dtype=np.float32)).resize((1024,1024),Image.Resampling.BILINEAR)
    return np.array(big.crop((0,0,W,H)).resize((w,h),Image.Resampling.BILINEAR))

def select(masks, scores, pos, neg, core):
    """Pick among the publisher's three candidates without touching labels."""
    candidates=[]
    for k,m in enumerate(masks):
        # Avoid choosing a tiny seed patch or masks that swallow face anchors.
        hit = sum(bool(m[y,x]) for x,y in pos)
        leak = sum(bool(m[y,x]) for x,y in neg)
        share=float(np.count_nonzero(m&core)/max(1,np.count_nonzero(core)))
        candidates.append((k,hit,leak,share,round(float(scores[k]),6)))
    admissible=[r for r in candidates if r[1]>=max(2,len(pos)-1) and r[2]==0 and r[3]>=.45]
    if not admissible:return None,candidates
    return max(admissible,key=lambda r:(r[4],r[3],-r[0]))[0],candidates

def score(pred,labels,lock):
    skin=labels==48;strand=labels==96;core=labels==144
    return dict(skin=int(skin.sum()),skinProposed=int((pred&skin).sum()),strands=int(strand.sum()),
                strandsProposed=int((pred&strand).sum()),crown=int(core.sum()),crownProposed=int((pred&core).sum()),
                lockedProposed=int((pred&lock).sum()))

def run(a, evaluate_edge=None):
    import onnxruntime as ort
    ort.set_default_logger_severity(3); ort.disable_telemetry_events()
    if any(hash_file(a.weights/f)!=digest for f,digest in FILES.items()):
        raise ValueError("Model digest mismatch")
    opt=ort.SessionOptions();opt.intra_op_num_threads=4;opt.inter_op_num_threads=1
    def build(n):
        s=ort.InferenceSession(str(a.weights/n),opt,providers=["CPUExecutionProvider"])
        return s
    enc=build("vision_encoder_quantized.onnx");dec=build("prompt_encoder_mask_decoder_quantized.onnx")
    cfg=json.loads((a.weights/"preprocessor_config.json").read_text())
    manifest=json.loads(a.manifest.read_text());rows=[]
    for row in manifest["cases"]:
        key=row["id"]; side=a.fields/f"{key}.json";ref=json.loads(side.read_text())
        if ref["photoSha256"]!=row["sha256"] or ref["manifestSha256"]!=hash_file(a.manifest):
            raise ValueError("Unbound detector evidence")
        if ref["status"]!="FROZEN_FIELDS":
            rows.append(dict(id=key,expected=row["expected"],status="INTAKE_WITHHELD",reason=ref["reason"]))
            continue
        source=a.manifest.parent/row["source"]
        if hash_file(source)!=row["sha256"]:raise ValueError("Source digest mismatch")
        picture=Image.open(source).convert("RGB");w,h=picture.size
        if (ref["width"],ref["height"])!=picture.size:raise ValueError("Geometry mismatch")
        fields={k:np.frombuffer(base64.b64decode(ref[k],validate=True),dtype=np.uint8).reshape(h,w)/255.
                for k in ("hair","skin","other","alpha")}
        fields["lock"]=np.frombuffer(base64.b64decode(ref["lock"],validate=True),dtype=np.uint8).reshape(h,w)>0
        pos,neg=choose_points(ref["face"],fields)
        if len(pos)<2 or len(neg)<2:
            rows.append(dict(id=key,expected=row["expected"],status="INSUFFICIENT_AUTOMATIC_POINTS"));continue
        t,shape=input_tensor(picture,cfg);E,PE=enc.run(None,{"pixel_values":t}); W,H=shape
        points=np.asarray(pos+neg,np.float32)*np.array([W/w,H/h],np.float32)
        iou,logits=dec.run(None,{"input_points":points[None,None],"input_labels":
           np.asarray([1]*len(pos)+[0]*len(neg),np.int64)[None,None],"image_embeddings":E,
           "image_positional_embeddings":PE})
        masks=[normalize_logits(v,shape,picture.size)>0 for v in logits[0,0]]
        chosen,picks=select(masks,iou[0,0],pos,neg,fields["alpha"]>.95)
        fixed=dict(id=key,expected=row["expected"],status="COMPARED" if chosen is not None else "PROMPT_HEAD_WITHHELD",
                   positiveSeeds=len(pos),negativeSeeds=len(neg),candidateSummary=picks,chosen=chosen)
        # Freeze predictions before reading the unrelated developer marks.
        base=fields["alpha"]>=.10;lock=fields["lock"]
        proposed={"baseline":base}
        if chosen is not None:
            pred=masks[chosen]
            proposed.update(samProtected=pred&~lock,intersection=pred&base&~lock)
        edge=None
        if evaluate_edge is not None and chosen is not None:
            # The optional lab callback sees no developer mask or scoring data.
            edge=evaluate_edge(picture,fields,masks[chosen],ref["face"])
        mask=a.manifest.parent/row["mask"]
        if hash_file(mask)!=row["maskSha256"]:raise ValueError("Label digest mismatch")
        labels=np.asarray(Image.open(mask).convert("L"))
        fixed["scores"]={n:score(p,labels,lock) for n,p in proposed.items()}
        if edge:
            fixed["fractional"]={n:{**score(alpha>=.10,labels,lock),
                "partialOnStrand":int(((alpha>=.10)&(alpha<.95)&(labels==96)).sum()),
                "meanProposedStrandAlpha":round(float(alpha[labels==96].mean()),6)}
                for n,alpha in edge["masks"].items()}
            avail=edge["anchoring"]
            classes=("outside","unknown","opaqueAnchor","backgroundAnchor","originalLock")
            fixed["strandAnchoring"]={name:int(((avail==i)&(labels==96)).sum()) for i,name in enumerate(classes)}
            y,x=np.mgrid[:h,:w]
            f=ref["face"];fx,fy,fw,fh=(f[k] for k in ("x","y","width","height"))
            on_locked=(avail==4)&(labels==96)
            semantic=fields["skin"]>.69
            center=(x>fx+.15*fw)&(x<fx+.85*fw)&(y>fy+.28*fh)&(y<fy+1.12*fh)
            other=(fields["other"]>.78)&(fields["hair"]<.52)
            fixed["lockedStrandSignals"]={"semanticSkin":int((on_locked&semantic).sum()),
                "faceCenter":int((on_locked&center).sum()),"other":int((on_locked&other).sum()),
                "unexplainedAfterQuantization":int((on_locked&~(semantic|center|other)).sum())}
            for alpha in edge["masks"].values():alpha.fill(0)
            avail.fill(0)
        rows.append(fixed)
    return dict(id="ABC-L07-SLIMSAM-15",revision=REV,modelLicense="Apache-2.0 per ONNX publisher",
      modelSha256=FILES,inputSha256=hash_file(a.manifest),onnxruntime=ort.__version__,evidence="LOCAL_MASK_PROPOSAL_ONLY",
      routedInStudio=False,independentReview=False,physicalIphone=False,releaseAccepted=False,results=rows)

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for arg in ("weights","fields","manifest"):parser.add_argument(arg,type=Path)
    print(json.dumps(run(parser.parse_args()),indent=2))
