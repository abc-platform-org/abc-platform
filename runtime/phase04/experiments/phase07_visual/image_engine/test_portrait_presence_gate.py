import copy
import unittest
from portrait_presence_gate import face_presence

FACE=dict(x=60,y=80,w=120,h=140,confidence=.86,points=[
    (.28,.38),(.47,.38),(.37,.46),(.37,.54),(.22,.44),(.56,.44)])

class PortraitPresenceTest(unittest.TestCase):
    def test_valid_result_is_presence_only(self):
        self.assertEqual(face_presence([FACE],320,320),"PRESENCE_ONLY")

    def test_none_multiple_or_invalid_frame_withhold(self):
        self.assertEqual(face_presence([],320,320),"WITHHOLD_NO_UNAMBIGUOUS_FACE")
        self.assertEqual(face_presence([FACE,FACE],320,320),"WITHHOLD_NO_UNAMBIGUOUS_FACE")
        self.assertEqual(face_presence([FACE],1,320),"WITHHOLD_INVALID_FRAME")

    def test_wrong_geometry_and_untrusted_confidence_withhold(self):
        for patch in (dict(x=-1),dict(w=10),dict(h=300),dict(confidence=.59),dict(confidence=True),
                      dict(confidence=float("nan")),dict(points=[])):
            case={**FACE,**patch}
            self.assertEqual(face_presence([case],320,320),"WITHHOLD_INVALID_GEOMETRY",str(patch))

    def test_hallucinated_landmark_order_withholds(self):
        bad=copy.deepcopy(FACE)
        bad["points"][2],bad["points"][3]=bad["points"][3],bad["points"][2]
        self.assertEqual(face_presence([bad],320,320),"WITHHOLD_INVALID_GEOMETRY")

if __name__=="__main__":
    unittest.main()
