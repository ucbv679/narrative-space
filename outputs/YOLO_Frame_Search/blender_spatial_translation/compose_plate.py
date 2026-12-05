"""Create one review plate from the rendered Blender scenes."""
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont,ImageOps

ROOT=Path(__file__).resolve().parent
plate=Image.new('RGB',(1540,1340),'#F3F1EB')
draw=ImageDraw.Draw(plate)
ink='#243631'
subtle='#53675e'

def text(x,y,value,size=20,bold=False,color=ink):
    font='Arial Bold.ttf' if bold else 'Arial.ttf'
    face=ImageFont.truetype('/System/Library/Fonts/Supplemental/'+font,size)
    draw.text((x,y),value,font=face,fill=color)

text(30,22,'THE HATEFUL EIGHT',15,True)
text(30,49,'From film to space',42,True)
text(30,107,'A meeting court, two character branches, a return loop, and an opening that controls what you see.',22,color=subtle)
for x,label,color in [
    (30,'Viewing','#147875'),
    (219,'Time','#ad610d'),
    (370,'Character relationships','#81446b'),
]:
    draw.rounded_rectangle((x,150,x+17,167),radius=3,fill=color)
    text(x+25,147,label,18,True)

def panel(x,y,h,title,filename,caption):
    draw.rounded_rectangle((x,y,x+733,y+h),radius=16,fill='white',outline='#d8dcd3')
    text(x+15,y+11,title,22,True)
    view=Image.open(ROOT/filename).convert('RGB')
    view=ImageOps.contain(view,(701,h-86),Image.Resampling.LANCZOS)
    plate.paste(view,(x+16+(701-view.width)//2,y+47))
    text(x+15,y+h-32,caption,17,color=subtle)

panel(30,186,615,'Spatial overview','01_Overview.png','The entrance leads to a shared court and separates into two alcoves.')
panel(777,186,615,'Reading plan','02_Plan.png','The amber route repeats a threshold and returns to the same court.')
panel(30,815,485,'Through the opening','03_Through_Opening.png','The teal marker is in view. The amber marker is occluded by the partition.')
panel(777,815,485,'Around the screen','04_Around_Screen.png','Walking into the side room reveals the amber marker.')
text(30,1312,'Architectural interpretation using selected frames and the confirmed flashback interval.',16,color=subtle)
plate.save(ROOT/'Spatial_Translation_Preview.jpg',quality=94)
