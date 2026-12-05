from pathlib import Path
from PIL import Image,ImageDraw,ImageFont,ImageOps
import json
root=Path(__file__).resolve().parent
e=json.loads((root/'Event_Architecture_Evidence.json').read_text())['events']
sheet=Image.new('RGB',(1580,1460),'#eeeee9')
draw=ImageDraw.Draw(sheet)

def text(x,y,message,size=20,bold=False,fill='#233932'):
    font=ImageFont.truetype('/System/Library/Fonts/Supplemental/'+('Arial Bold.ttf' if bold else 'Arial.ttf'),size)
    draw.text((x,y),message,font=font,fill=fill)

def card(x,y,w,h,title,filename,caption=None):
    draw.rounded_rectangle((x,y,x+w,y+h),radius=13,fill='white',outline='#d7dcd3')
    text(x+14,y+10,title,21,True)
    im=Image.open(root/filename).convert('RGB')
    im=ImageOps.contain(im,(w-24,h-(78 if caption else 54)),Image.Resampling.LANCZOS)
    sheet.paste(im,(x+(w-im.width)//2,y+42))
    if caption:
        text(x+14,y+h-27,caption,15)

text(28,22,'THE HATEFUL EIGHT  /  NARRATIVE ARCHITECTURE',15,True)
text(28,49,'Nine turning points',44,True)
text(28,105,'The film order runs 01–09. In story order, the earlier layer 06–07 precedes 01.',20)
text(28,135,'The raised threshold 07 sits above 03. Dotted character lines link event membership across cuts.',18)
card(27,174,929,625,'Event-driven spatial model','01_Event_Architecture.png','Admission, withholding, isolation, return, renegotiation and convergence shape the layout.')
card(973,174,579,302,'03  |  First threshold','03_First_Threshold.png','A slit shows one fragment of the encounter.')
card(973,489,579,310,'07  |  The same threshold revisited','04_Threshold_Revisited.png','The elevated viewpoint reveals the second fragment.')

for i,n in enumerate(e):
    x=27+i%3*513
    y=817+i//3*205
    t=n['time']
    draw.rounded_rectangle((x,y,x+498,y+190),radius=11,fill='white',outline='#d7dcd3')
    text(x+13,y+9,f"{n['number']:02}   {t//3600:02}:{t//60%60:02}:{t%60:02}   {n['title']}",17,True)
    im=Image.open(n['image'])
    im=im.crop((0,n['crop'][0],im.width,n['crop'][1])).resize((470,150),Image.Resampling.LANCZOS)
    sheet.paste(im,(x+14,y+34))
text(28,1435,'Film stills are references for selected beats. Scene correspondence and role proposals retain their source status.',15)
sheet.save(root/'Nine_Turning_Points_Preview.jpg',quality=94)
