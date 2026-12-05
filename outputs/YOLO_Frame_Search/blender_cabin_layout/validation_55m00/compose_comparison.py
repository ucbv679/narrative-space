"""Make a reference plate with the raw render, 50% overlay and point offsets."""
import json
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont

OUT=Path(__file__).resolve().parent
data=json.loads((OUT/'camera_fit.json').read_text())
film=Image.open(OUT/'Cabin_55m00_Film.jpg').convert('RGB')
render=Image.open(OUT/'Cabin_55m00_Render.png').convert('RGB')
assert film.size==render.size==(960,350)
overlay=Image.blend(film,render,.5)
overlay.save(OUT/'Cabin_55m00_50pct_Overlay.png')
sheet=Image.new('RGB',(1510,850),'#f1f0e9')
draw=ImageDraw.Draw(sheet)

def text(point,content,size=18,color='#29443a',bold=False):
    name='Arial Bold.ttf' if bold else 'Arial.ttf'
    font=ImageFont.truetype('/System/Library/Fonts/Supplemental/'+name,size)
    draw.text(point,content,font=font,fill=color)

text((28,20),'THE HATEFUL EIGHT',15,bold=True)
text((28,48),'55:00 | Wide view validation',39,bold=True)
text((28,100),'Camera fitted to both windows and the partly obscured threshold. The table was held out.',21)
panels=[(28,148,'Film frame',film),(763,148,'Blender render',render),
        (28,479,'50% overlay',overlay),(763,479,'Landmark check',film)]
for x,y,title,im in panels:
    draw.rounded_rectangle((x,y,x+719,y+317),radius=13,fill='white',outline='#d4dbd1')
    text((x+13,y+9),title,19,bold=True)
    sheet.paste(im.resize((692,252),Image.Resampling.LANCZOS),(x+13,y+43))
orange='#ffc66c'
mint='#85f4c3'
for rec in data['landmarks']:
    a,b=[(776+x*692/960,522+y*252/350) for x,y in [rec['observed'],rec['predicted']]]
    draw.line((a,b),fill='#fff2dc',width=2)
    draw.ellipse((a[0]-5,a[1]-5,a[0]+5,a[1]+5),outline=mint,width=3)
    draw.rectangle((b[0]-5,b[1]-5,b[0]+5,b[1]+5),outline=orange,width=3)
    if not rec['fit']:
        text((a[0]-55,a[1]+11),'Table',17,'white',True)

draw.ellipse((29,813,41,825),fill='#277656')
text((49,809),'Film landmark',17)
draw.rectangle((210,813,222,825),fill='#ba6917')
text((230,809),'Model projection',17)
text((763,809),'Model table center falls right of the observed center at all three trial focal lengths.',17)
sheet.save(OUT/'Cabin_55m00_Validation.jpg',quality=94)
