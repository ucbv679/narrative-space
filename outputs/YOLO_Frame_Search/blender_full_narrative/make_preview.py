"""Show the entire chronology with its numbered frame evidence."""
import json
from pathlib import Path
from math import sin,cos,pi
from PIL import Image,ImageDraw,ImageFont,ImageOps

ROOT=Path(__file__).resolve().parent
d=json.loads((ROOT/'Full_Film_Evidence.json').read_text())
pic=Image.new('RGB',(1680,1360),'#efeee9')
draw=ImageDraw.Draw(pic)
def text(x,y,label,size=20,bold=False,color='#254039'):
    face='Arial Bold.ttf' if bold else 'Arial.ttf'
    font=ImageFont.truetype('/System/Library/Fonts/Supplemental/'+face,size)
    draw.text((x,y),label,fill=color,font=font)
def time(t):
    value=int(t)
    return f'{value//3600:02}:{value//60%60:02}:{value%60:02}'

text(26,22,'THE HATEFUL EIGHT  /  ABSTRACT NARRATIVE SPACE',15,True)
text(26,46,'Full film | Character paths',45,True)
text(26,103,f"{d['frame_count']:,} sampled frames   ·   10 individual paths   ·   1 shared supporting-cast line",21)
roles=list(d['roles'].values())
for i,role in enumerate(roles):
    x=29+i*139
    draw.ellipse((x,147,x+12,159),fill=role['color'])
    text(x+17,141,'Supporting cast' if role['group'] else role['name'],15,True)
for x,w,title,name in [
    (25,800,'Spatial overview','01_Full_Film_Overview.png'),
    (837,818,'Film playback order · numbered reference frames','02_Film_Chronology.png'),
]:
    draw.rounded_rectangle((x,180,x+w,901),radius=16,fill='white',outline='#d2dbd3')
    text(x+16,195,title,23,True)
    image=ImageOps.contain(Image.open(ROOT/name).convert('RGB'),(w-26,622),Image.Resampling.LANCZOS)
    anchor=(x+(w-image.width)//2,231)
    pic.paste(image,anchor)
    if name.startswith('02'):
        pins=[]
        positions=[(anchor[0]+(e['center'][0]/49+.5)*image.width,
                    anchor[1]+(.5-e['center'][1]/49)*image.height) for e in d['events']]
        for event,(px,py) in zip(d['events'],positions):
            candidates=[(px+radius*cos(angle*pi/4),py+radius*sin(angle*pi/4))
                        for radius in (22,34,48,63) for angle in range(8)]
            qx,qy=next(((u,v) for u,v in candidates
                       if all((u-a)**2+(v-b)**2>=24**2 for a,b in pins)
                       and all((u-a)**2+(v-b)**2>=12**2 for a,b in positions)),candidates[-1])
            pins.append((qx,qy))
            draw.line((px,py,qx,qy),fill='#ebeadb',width=2)
            draw.ellipse((qx-11,qy-11,qx+11,qy+11),fill='#24453f',outline='white',width=1)
            text(qx-(7 if event['number']>=10 else 4),qy-8,str(event['number']),13,True,'white')
    text(x+17,865,'Amber bridge connects the earlier events to the start of the main story.' if x==25 else
         'Solid lines mark neighboring observations. Dashes link missing intervals.',17)

for i,event in enumerate(d['events']):
    x=25+(i%7)*233
    y=924+(i//7)*188
    draw.rounded_rectangle((x,y,x+222,y+173),radius=10,fill='white',outline='#d4dbd4')
    ft=Image.open(event['image']).crop((0,190,1920,889)).resize((206,75),Image.Resampling.LANCZOS)
    pic.paste(ft,(x+8,y+35))
    text(x+8,y+8,f"{event['number']:02}   {time(event['time'])}",18,True)
    names=[d['roles'][r]['name'] for r in event['roles']]
    for k in range(0,len(names),3):
        text(x+8,y+120+16*(k//3),' / '.join(names[k:k+3]),12)
text(28,1314,'Frame associations retain their sources. Paths represent narrative continuity and film order.',16)
pic.save(ROOT/'Full_Film_Narrative_Preview.jpg',quality=94)
