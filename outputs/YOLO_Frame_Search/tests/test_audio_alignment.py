import io
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import audio_alignment as audio


def words(text,start=10):
    return [{'token':t,'start':start+i*.25,'end':start+i*.25+.2,'probability':.99} for i,t in enumerate(audio.tokens(text))]


class AudioAlignmentTests(unittest.TestCase):
    def test_exact_phrase_with_real_word_times(self):
        text='take those two guns and lay them on that rock over yonder'
        matches,ambiguous=audio.find_matches([{'id':1,'scene_id':2,'page':7,'text':text}],words(text))
        self.assertEqual(len(matches),1);self.assertEqual(ambiguous,0)
        self.assertEqual(matches[0]['start'],10);self.assertEqual(matches[0]['score'],1)

    def test_short_different_and_repeated_phrases_are_not_forced(self):
        text='take those two guns and lay them on that rock over yonder'
        turn={'id':1,'scene_id':2,'page':7,'text':text}
        self.assertEqual(audio.find_matches([turn],words('entirely different dialogue with no shared phrase here at all'))[0],[])
        self.assertEqual(audio.find_matches([{**turn,'text':'yes sir'}],words('yes sir'))[0],[])
        matches,ambiguous=audio.find_matches([turn],words(text,10)+words(text,80))
        self.assertEqual(matches,[]);self.assertGreater(ambiguous,0)

    def test_low_quality_audio_is_not_alignment_evidence(self):
        transcript={'segments':[{'avg_logprob':-2,'no_speech_prob':.1,'words':[
            {'word':'test','start':1,'end':2,'probability':.99}]}]}
        self.assertEqual(audio.transcript_words(transcript),[])

    def test_clip_duration_and_invalid_bounds(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with wave.open(str(root/'film_16khz_mono.wav'),'wb') as out:
                out.setparams((1,2,16000,0,'NONE','not compressed'));out.writeframes(b'\0\0'*16000*4)
            with patch.object(audio,'ROOT',root):
                with wave.open(io.BytesIO(audio.clip(1,3)),'rb') as clip:
                    self.assertEqual(clip.getnframes()/clip.getframerate(),2)
                for a,b in [(None,None),('nan',2),(-1,2),(2,1),(0,35),(0,6)]:
                    with self.assertRaises(ValueError):audio.clip(a,b)


if __name__=='__main__':unittest.main()
