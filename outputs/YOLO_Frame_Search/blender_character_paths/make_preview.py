"""Review sheet for the abstract model and the four film evidence frames."""
import json
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont,ImageOps

ROOT=Path(__file__).resolve().parent
data=json.loads((ROOT/'event_evidence.json').read_text())
im=Image.new('RGB',(1540,1250),'#eeeee9')
draw=ImageDraw.Draw(im)
def text(x,y,value,size=19,bold=False,color='#263b35'):
    font='Arial Bold.ttf' if bold else 'Arial.ttf'
    face=ImageFont.truetype('/System/Library/Fonts/Supplemental/'+font,size)
    draw.text((x,y),value,font=face,fill=color)

def tile(x,y,w,h,title,picture):
    draw.rounded_rectangle((x,y,x+w,y+h),radius=11,fill='white',outline='#d4dcd4')
    text(x+13,y+8,title,19,True)
    image=ImageOps.contain(picture.convert('RGB'),(w-24,h-51),Image.Resampling.LANCZOS)
    im.paste(image,(x+(w-image.width)//2,y+37))

text(28,24,'THE HATEFUL EIGHT  /  55:02–60:30',15,True)
text(28,49,'Six characters, four event nodes',39,True)
text(28,102,'Colored dashes connect selected film observations. The raised amber path belongs to the viewer.',20)
for i,(name,col) in enumerate(data['roles'].values()):
    x=30+i*162
    draw.ellipse((x,143,x+12,155),fill=col)
    text(x+19,137,name,18)
tile(28,174,735,488,'Path and event plan',Image.open(ROOT/'02_Character_Plan.png'))
tile(776,174,736,488,'Spatial overview',Image.open(ROOT/'01_Character_Paths.png'))
for i,event in enumerate(data['events']):
    t=event['time']
    x=28+i*373
    photo=Image.open(event['image_path']).crop((0,190,1920,889))
    tile(x,681,363,175,f"{event['key']}  |  {t//60:02}:{t%60:02}  ·  {event['label']}",photo)
    names=' / '.join(data['roles'][r][0] for r in event['roles'])
    text(x+10,862,names,18)
tile(28,902,735,298,'First encounter · the slit shows one fragment',Image.open(ROOT/'03_First_Encounter.png'))
tile(776,902,736,298,'Return bridge · the withheld fragment appears',Image.open(ROOT/'04_Revealed_Node.png'))
text(28,1214,'The return expresses the flashback as a spatial device. It does not assign a new timestamp to the scene.',17)
im.save(ROOT/'Character_Paths_Preview.jpg',quality=94)
