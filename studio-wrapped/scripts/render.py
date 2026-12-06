"""Render portable Wrapped display data to a standalone player and a silent H.264 MP4."""
from __future__ import annotations
import base64
import html
import io
import json
import math
import mimetypes
import shutil
import subprocess
from functools import lru_cache
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ASSETS = Path(__file__).resolve().parents[1] / "assets"
INK, CREAM, ORANGE = "#201927", "#fff1d9", "#ff8948"
ACCENTS = [ORANGE, "#c8f382", "#b9a4fd", "#93e1d8"]
FPS, TEAR = 24, 10


def encoder():
    try:
        from imageio_ffmpeg import get_ffmpeg_exe
        return get_ffmpeg_exe()
    except (ImportError, RuntimeError):
        if exe := shutil.which("ffmpeg"):
            return exe
        raise ValueError("Install requirements.txt to enable MP4 encoding.")


@lru_cache(maxsize=160)
def font(path, size):
    return ImageFont.truetype(str(path), size)


def fit(draw, text, bounds, family, color, size, limit=1):
    x, y, right, bottom = bounds
    if not text: return
    size = max(6, int(size))
    while True:
        face = font(family, size)
        lines = [""]
        for word in str(text).split():
            proposal = (lines[-1] + " " + word).strip()
            if lines[-1] and draw.textlength(proposal, font=face) > right-x:
                lines.append(word)
            else: lines[-1] = proposal
        height = int(size*1.06)
        fits = len(lines) <= limit and height*len(lines) <= bottom-y and all(draw.textlength(v,font=face)<=right-x for v in lines)
        if fits or size<=6: break
        size = max(6, size-max(1,int(size*.055)))
    top = y+(bottom-y-height*len(lines))/2
    for i, line in enumerate(lines):
        draw.text((x,top+i*height),line,font=face,fill=color,anchor="lt")


@lru_cache(maxsize=8)
def haze(w,h,side):
    small=Image.new("RGB",(96,96))
    colors=[]
    for j in range(96):
        for i in range(96):
            x=i/95 if side else 1-i/95
            a=math.exp(-5*((x-.92)**2+(j/95+.1)**2))
            b=math.exp(-6*((x-.05)**2+(j/95-.92)**2))
            colors.append((int(26+106*a+43*b),int(20+48*a+74*b),int(32+156*a+48*b)))
    small.putdata(colors)
    return small.resize((w,h),Image.Resampling.BICUBIC)


def card(story,s,j,size,display,body,logo):
    w,h=size
    wide=w>h
    sc=min(w,h)/540
    im=haze(w,h,j%2).copy()
    d=ImageDraw.Draw(im)
    accent=ACCENTS[j%4]
    def box(x,y,r,b): return int(w*x),int(h*y),int(w*r),int(h*b)
    def words(t,bounds,n,col,family=display,lines=1):
        fit(d,t,box(*bounds),family,col,n*sc,lines)
    if s["motif"] in {"orbit","pulse","opener"}:
        for k in range(7):
            points=[]
            for v in range(161):
                a=v*math.tau/160
                xx=w*(.24+.009*k)*math.cos(a)
                yy=h*(.082+.008*k)*math.sin(a)
                points.append((w*.85+.946*xx+.324*yy,h*.96-.324*xx+.946*yy))
            d.line(points,fill=[accent,"#897297","#54475c"][k%3],width=max(2,int(sc*2)))
    elif s["motif"]=="finish":
        for k,col in enumerate([accent,"#826388",CREAM]):
            d.line([(0,h*(.90+k*.023)),(w*.48,h*(.965+k*.023)),(w,h*(.805+k*.023))],fill=col,width=max(2,int(3*sc)))
    else:
        for row in range(8):
            for col in range(17):
                x=w*(.67+col*.022);y=h*(.88+row*.018)-col*sc
                r=sc*(2.3 if (row+col)%3==0 else 1.4)
                d.ellipse((x-r,y-r,x+r,y+r),fill=accent if (row+col)%5==0 else "#6a5a73")
    if logo:
        icon=logo.copy()
        icon.thumbnail((int(w*.14),int(h*.06)),Image.Resampling.LANCZOS)
        im.paste(icon,(int(w*.056),int(h*.035)),icon)
        left=.066+icon.width/w
    else:
        x,y=int(w*.061),int(h*.064);r=int(6*sc)
        d.ellipse((x-r,y-r,x+r,y+r),fill=ORANGE)
        left=.083
    words(story["studio"],(left,.027,.795,.097),21,CREAM,body)
    words(story["from"][:4],(.855,.027,.945,.097),24,accent)
    d.line((w*.056,h*.11,w*.945,h*.11),fill="#73617c",width=max(1,int(sc)))
    rows=s["rows"]
    if not rows:
        words(s["label"].upper(),(.057,.18,.94,.277),26,accent,body,2)
        words(s["title"],(.051,.29,.945,.65),141 if wide else 117,CREAM if s["motif"]=="opener" else accent,display,2)
        words(s["caption"],(.058,.655,.935,.80),37,CREAM,body,2)
        return im
    if wide:
        words(s["label"].upper(),(.058,.18,.445,.29),23,accent,body,2)
        words(s["title"],(.053,.29,.45,.64),77,CREAM,display,3)
        words(s["caption"],(.058,.645,.445,.82),25,ACCENTS[3],body,3)
        area=(.49,.163,.944,.86)
    else:
        words(s["label"].upper(),(.058,.14,.94,.204),21,accent,body,2)
        words(s["title"],(.052,.21,.945,.34),68,CREAM,display,2)
        words(s["caption"],(.058,.35,.94,.422),25,ACCENTS[3],body,2)
        area=(.057,.43,.945,.905)
    x,y,r,b=box(*area)
    rh=min(int(h*(.143 if wide else .085)),(b-y)//len(rows))
    y+=(b-y-rh*len(rows))//2
    pad=int(11*sc)
    split=int(r-(r-x)*max(min(.51,len(str(v))*.022+.19) for _,v in rows))
    for k,(name,val) in enumerate(rows):
        top=y+k*rh;bottom=top+rh-max(3,int(2*sc));inner=max(2,rh//14)
        d.rounded_rectangle((x,top,r,bottom),radius=max(2,int(4*sc)),fill=CREAM if k==0 else "#352c40")
        fit(d,name,(x+pad,top+inner,split-pad,bottom-inner),body,INK if k==0 else CREAM,min(rh*.62,31*sc),2)
        d.line((split,top+inner,split,bottom-inner),fill="#948497",width=max(1,int(sc)))
        fit(d,val,(split+pad,top+inner,r-pad,bottom-inner),display,INK if k==0 else accent,min(rh*.72,41*sc))
    return im


def jpeg(im):
    b=io.BytesIO()
    im.save(b,"JPEG",quality=92,subsampling=0)
    return b.getvalue()


def wipe(previous,current,q):
    w,h=current.size
    edge=w*(1.16*(1-(1-q)**2)-.075)
    cuts=[(edge+w*((.023 if i%2 else -.023)+.042*(i/20-.5)),i*h/20) for i in range(21)]
    mask=Image.new("L",(w,h))
    ImageDraw.Draw(mask).polygon([(0,0),*cuts,(0,h)],fill=255)
    im=Image.composite(current,previous,mask)
    ImageDraw.Draw(im).line(cuts,fill=CREAM,width=max(2,w//220))
    return im


def video(path,frames,counts,audio):
    cmd=[encoder(),"-hide_banner","-loglevel","error","-y","-f","image2pipe","-c:v","mjpeg","-framerate",str(FPS),"-i","pipe:0"]
    if audio:
        duration=sum(counts)/FPS
        cmd+=["-stream_loop","-1","-i",str(audio),"-map","0:v:0","-map","1:a:0","-c:a","aac","-b:a","144k",
              "-af",f"afade=t=out:st={max(0,duration-.45):.3f}:d=0.45","-t",f"{duration:.8f}"]
    else:cmd+=["-an"]
    cmd+=[
         "-vf","scale=in_range=full:out_range=tv:out_color_matrix=bt709,format=yuv420p","-c:v","libx264","-preset","veryfast","-crf","19",
         "-threads","2","-color_primaries","bt709","-colorspace","bt709","-color_trc","bt709","-movflags","+faststart",str(path)]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as proc:
        for j,(payload,count) in enumerate(zip(frames,counts)):
            if j:
                with Image.open(io.BytesIO(frames[j-1])) as old, Image.open(io.BytesIO(payload)) as new:
                    for k in range(TEAR):
                        proc.stdin.write(jpeg(wipe(old,new,(k+1)/TEAR)))
            for _ in range(count-(TEAR if j else 0)):
                proc.stdin.write(payload)
        proc.stdin.close()
        if proc.wait():raise ValueError("The video encoder could not complete this export.")


def render(story,dest,formats,size=None,display=None,body=None,logo_file=None,audio_file=None,silent=False):
    if story.get("schema_version")!=1 or not story.get("scenes"):
        raise ValueError("Supply Wrapped display data with at least one scene.")
    size=size or ((1920,1080) if story["edition"]=="studio" else (1080,1920))
    audio=None if silent else audio_file or (ASSETS/"pulse.m4a" if story["edition"]=="member" else None)
    logo=None
    if logo_file:
        with Image.open(logo_file) as im:logo=im.convert("RGBA")
    frames=[jpeg(card(story,s,j,size,display or ASSETS/"display.ttf",body or ASSETS/"body.ttf",logo)) for j,s in enumerate(story["scenes"])]
    counts=[round(FPS*(max(4.0,2.5+.60*len(s["rows"])) if s["rows"] else 3.6)) for s in story["scenes"]]
    if "html" in formats:
        show=[{"src":"data:image/jpeg;base64,"+base64.b64encode(f).decode(),"duration":n/FPS,
               "alt":" ".join([s["label"],s["title"],s["caption"],*[" ".join(r) for r in s["rows"]]])}
              for f,n,s in zip(frames,counts,story["scenes"])]
        page=(ASSETS/"player.html").read_text(encoding="utf-8").replace("{{TITLE}}",html.escape(story["studio"]+" · Studio Wrapped")).replace("{{CARDS}}",json.dumps(show).replace("<","\\u003c"))
        soundtrack=""
        if audio:
            mime=mimetypes.guess_type(str(audio))[0] or "audio/mpeg"
            soundtrack="data:"+mime+";base64,"+base64.b64encode(Path(audio).read_bytes()).decode()
        page=page.replace("{{SOUNDTRACK}}",soundtrack)
        (dest/"Wrapped.html").write_text(page,encoding="utf-8")
    if "mp4" in formats:video(dest/"Wrapped.mp4",frames,counts,audio)

