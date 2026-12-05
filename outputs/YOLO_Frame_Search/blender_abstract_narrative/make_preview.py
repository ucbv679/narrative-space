from pathlib import Path
from PIL import Image,ImageDraw,ImageFont,ImageOps

ROOT=Path(__file__).resolve().parent
sheet=Image.new('RGB',(1560,1160),'#ecebe5')
draw=ImageDraw.Draw(sheet)
def title(x,y,text,size=23,bold=False):
    font=ImageFont.truetype('/System/Library/Fonts/Supplemental/'+('Arial Bold.ttf' if bold else 'Arial.ttf'),size)
    draw.text((x,y),text,font=font,fill='#23363b')
title(29,21,'THE HATEFUL EIGHT  /  SPATIAL INTERPRETATION',15,True)
title(29,49,'Abstract narrative space',40,True)
title(29,103,'A single event seen first in fragments, then from above on the return.',21)

def panel(x,y,w,h,headline,file,caption):
    draw.rounded_rectangle((x,y,x+w,y+h),radius=12,fill='#fdfcf8',outline='#d9dcd4')
    title(x+14,y+11,headline,20,True)
    im=ImageOps.contain(Image.open(ROOT/file).convert('RGB'),(w-26,h-82),Image.Resampling.LANCZOS)
    sheet.paste(im,(x+(w-im.width)//2,y+43))
    title(x+14,y+h-29,caption,16)

panel(29,153,751,581,'Overview','01_Abstract_Overview.png','Two levels turn a shared void into a place of convergence and return.')
panel(794,153,737,581,'Routes','02_Abstract_Plan.png','Two ground paths divide and meet. The amber loop rises above them.')
panel(29,749,751,381,'First encounter','03_First_Encounter.png','A slit reveals one fragment and withholds the other.')
panel(794,749,737,381,'From the return bridge','04_Return_View.png','The second pass reveals the event field from a different height.')
sheet.save(ROOT/'Abstract_Narrative_Preview.jpg',quality=94)
