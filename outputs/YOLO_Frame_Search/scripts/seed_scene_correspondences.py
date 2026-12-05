"""First visual-context pass for the current local cut, all ranges remain proposals."""
import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from database import Store,DEFAULT_DB
import scene_alignment

# Film playback time, not reconstructed story chronology. Ranges were informed by contact-sheet inspection; thumbnail anchors sample their context.
ROWS=[
(1,'00:34','05:00',['00:36','00:40'],'Opening snow landscape / crucifix sequence. Broad establishing-shot correspondence; exact shot boundaries remain unconfirmed.'),
(2,'05:02','11:34',['06:00','08:00','10:00'],'Coach driver, horses and the roadside encounter with Marquis. The cut intercuts coach interiors and the snow outside.'),
(3,'11:36','12:24',['12:00'],'Moving horse-hoof / snowy road insert between the roadside encounter and the coach conversation.'),
(4,'12:26','15:36',['14:00'],'Marquis, John and Daisy inside the moving coach; interior conversation matches the script setting.'),
(5,'15:38','19:00',['16:00','18:00'],'Snowy travel shots intercut with the coach conversation. This script entry contains a BACK TO THE STAGECOACH transition, so it is not exterior-only.'),
(6,'19:04','22:02',['20:00','22:00'],'John and Marquis outside the stopped coach. Approximate roadside discussion range.'),
(7,'22:08','26:30',['24:00','26:00'],'Chris appears as the stranger on the snowy road. Chapter-opening description has no INT/EXT heading.'),
(8,'22:40','26:30',['24:00'],'Interior viewpoints are intercut with Chris outside the coach. Candidate context overlaps the roadside entry; exact reverse-shot boundaries need checking.'),
(10,'23:00','26:40',['24:00','26:00'],'Chris speaks to the coach passengers before boarding. Exterior / interior reverse shots span this context; exact script cut is unconfirmed.'),
(11,'25:30','27:30',['26:00','27:00'],'End of the roadside negotiation and transition back into the coach. Approximate transition range.'),
(12,'26:48','35:00',['28:00','30:00','32:00','34:00'],'Chris and Marquis seated in the moving coach with John and Daisy. Long coach conversation before arriving at the cabin.'),
(15,'00:34','05:00',['02:00','04:00'],'The crucifix establishing image appears near the film opening. Possible reordered visual correspondence, not a verified match to the full scripted coach-passing action.'),
(16,'35:14','36:30',['36:00'],'Coach arrival at the snowy cabin exterior. Arrival context is clear; exact scene boundaries are approximate.'),
(18,'36:24','37:30',['36:30','37:00'],'Passengers get out near the cabin. Snowy arrival / entry context, before the cabin interior sequence.'),
(19,'37:32','43:30',['38:00','40:00','42:00'],'John and Daisy enter the cabin and encounter Oswaldo and the seated occupants. Cabin interior and introductions visually correspond.'),
(20,'43:32','44:30',['44:00'],'Horses are led across the snowy yard toward the stable.'),
(21,'44:34','45:18',['45:00'],'Stable interior with the horses and men sheltering inside.'),
(22,'45:20','46:52',['46:00'],'Chris and the driver outside in the storm; rope / yard context between stable and cabin.'),
(23,'46:54','52:12',['47:00','48:00','50:00','52:00'],'John, Daisy and Oswaldo inside the cabin, with Joe introduced nearby. Candidate cabin conversation before the returning men enter.'),
(24,'52:14','52:40',['52:14','52:32'],'Brief cabin-door views immediately before Chris and the driver enter. Door-side viewpoints and exact scene boundary remain approximate.'),
(25,'52:40','56:36',['53:00','54:00','56:00'],'Chris and the driver return through the cabin door, followed by the interior conversation.'),
(26,'56:40','59:06',['57:00','58:00','59:00'],'Marquis and Bob finish their stable conversation and approach the open door.'),
(27,'59:08','73:30',['60:00','62:00','66:00','70:00'],'Chris and the old general near the fireplace, with the wider cabin conversation. Long approximate conversation range.'),
(28,'73:30','80:30',['74:00','78:00','80:00'],'Cabin actions leading toward the shared meal. The script entry starts outside but continues BACK INSIDE; the full exterior/body-moving action has not been verified.'),
(30,'79:00','90:06',['80:00','82:00','84:00','88:00'],'Meal and Marquis addressing the old general inside the cabin. Approximate context before the snowy flashback.'),
(31,'90:08','92:00',['91:00','92:00'],'Snowy mountain flashback with the men, intercut with the old general in the cabin.'),
(32,'90:08','94:58',['91:00','93:00','94:00'],'Same snow-flashback / old-general confrontation context. Script and film cuts differ; the specific second flashback and final confrontation boundaries remain unverified.'),
(33,'95:42','96:40',['96:00'],'Wide cabin view after the confrontation. Approximate chapter-opening tableau context.'),
(34,'96:40','98:00',['97:00'],'Blue coffee-pot insert within the reveal sequence. Object / scene-context correspondence; the exact poisoning action and cut boundaries need checking.'),
(36,'98:00','119:26',['100:00','104:00','110:00','118:00'],'Extended cabin sequence involving Daisy, the coffee and the armed confrontation. Broad sequence candidate, not a precise single-shot alignment.'),
(37,'119:44','120:24',['120:00'],'Crucifix in bright morning light, with the film indicating Earlier That Morning.'),
(38,'120:24','122:40',['120:20','121:40','122:20'],'Earlier-morning coach arrival at the cabin. This is the main flashback, not the later arrival of John and Daisy.'),
(39,'122:40','128:30',['124:00','126:00','128:00'],'Minnie, Judy and the four passengers inside the cabin during the earlier-morning sequence.'),
(40,'121:40','122:30',['122:20'],'Two drivers on the coach outside the cabin. Possible intercut / reordered match relative to the script interior sequence.'),
(41,'128:30','131:46',['129:40','130:00','131:40'],'Earlier-morning violence involving the passengers and cabin occupants. Candidate action sequence boundaries remain approximate.'),
(43,'133:28','136:46',['134:20','135:40','136:20'],'Jody addresses the seated old general after the killings. Cabin dialogue context visually corresponds.'),
(44,'131:48','133:18',['132:20','133:00'],'Horses and aftermath outside the cabin. Possible reordered exterior cleanup context; individual body-disposal actions remain unverified.'),
(47,'136:48','139:56',['137:40','139:00','139:40'],'The gang prepares inside the cabin before John and Daisy arrive. Context includes the return to the arrival moment.'),
(48,'139:32','139:56',['139:40'],'Brief replay of John and Daisy at the cabin near the end of the earlier-morning chapter. A short candidate, not the entire scripted reprise.'),
(50,'140:12','141:30',['141:00'],'Return to the present and the bed / injured Marquis sequence.'),
(51,'141:30','163:26',['142:00','148:00','156:00','162:00'],'Final cabin confrontation and bed sequence, before the end credits. Broad final-scene range.'),
]

def main():
    proposals=[dict(scene_id=i,start=a,end=b,anchors=ts,evidence=e) for i,a,b,ts,e in ROWS]
    # The first earlier-morning travel thumbnail is at 120:20, so keep its range inclusive.
    next(p for p in proposals if p['scene_id']==38)['start']='120:20'
    out=Path(__file__).resolve().parents[1]/'data/screenplay/alignment/first_pass.json'
    out.write_text(json.dumps({'method':'visual_context_first_pass','status':'proposed',
        'boundary_policy':'approximate; not transcript aligned','proposals':proposals},indent=2))
    print('Inserted',scene_alignment.seed(Store(DEFAULT_DB),proposals),'candidate scene correspondences.')

if __name__=='__main__':main()
