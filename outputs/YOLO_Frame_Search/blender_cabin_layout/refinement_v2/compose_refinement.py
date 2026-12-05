"""Show both camera checks with identical crop, framing, and landmark legend."""
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
import json

ROOT=Path(__file__).resolve().parent
study=ROOT.parent
data=json.loads((ROOT/'refinement.json').read_text())
sheet=Image.new('RGB',(1560,745),'#f0efe8')
draw=ImageDraw.Draw(sheet)

def text(x,y,message,size=18,bold=False,fill='#26443b'):
    face='Arial Bold.ttf' if bold else 'Arial.ttf'
    font=ImageFont.truetype('/System/Library/Fonts/Supplemental/'+face,size)
    draw.text((x,y),message,font=font,fill=fill)

text(30,24,'THE HATEFUL EIGHT',14,True)
text(30,49,'Cabin layout | Two-view refinement',36,True)
text(30,99,'The same camera is used before and after in each row. Markers show the observed and modeled tabletop centers.',20)
for i,(view,seconds) in enumerate(zip(data['views'],[3300,3600])):
    y=139+i*275
    draw.rounded_rectangle((28,y,1532,y+255),radius=13,fill='white',outline='#d4dcd1')
    tag=view['time'].replace(':','m')
    film=study.parent/'data'/'full_movie'/f'frame_{seconds:06d}s.jpg'
    source=Image.open(film).crop((0,190,1920,889))
    previous=study/('validation_55m00/Cabin_55m00_Render.png' if i==0 else 'Cabin_60m00.png')
    assets=[source,Image.open(previous),Image.open(ROOT/f'Cabin_{tag}_Refined.png')]
    headers=[
        view['time']+' · Film frame',
        f"Before · {view['before_error_px']:.0f} px",
        f"Refined · {view['after_error_px']:.0f} px",
    ]
    for j,(image,caption) in enumerate(zip(assets,headers)):
        x=45+j*496
        text(x,y+10,caption,19,True)
        sheet.paste(image.convert('RGB').resize((478,174),Image.Resampling.LANCZOS),(x,y+45))
        def marker(position,color,kind):
            px=x+position[0]*478/960
            py=y+45+position[1]*174/350
            points=(px-5,py-5,px+5,py+5)
            if kind=='film':
                draw.ellipse(points,outline=color,width=3)
            else:
                draw.rectangle(points,outline=color,width=3)
        marker(view['table'],'#85f4c3' if j==0 else '#236b54','film')
        if j>0:
            marker(view['before' if j==1 else 'after'],'#b2540a','model')
    text(45,y+226,'Window-side view favors the move toward the aisle.' if i==0 else
         'The chair-side view favors keeping the original table position.',16)

draw.ellipse((30,701,43,714),fill='#236b54')
text(51,697,'Film center',16)
draw.rectangle((161,701,174,714),fill='#b2540a')
text(182,697,'Model center',16)
text(374,697,'Distances are estimated image offsets on 960 × 350 reference frames.',16)
text(30,722,'The column depth and counter dimensions are provisional.',15)
sheet.save(ROOT/'Cabin_Refinement_Comparison.jpg',quality=94)
