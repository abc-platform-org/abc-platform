"""Direct regression of the pre-lock algorithm, not customer acceptance."""
import unittest
import numpy as np
from PIL import Image
from contact import prelock

class Controls(unittest.TestCase):
    def test_color_match_alone_does_not_paint_detached_skin_ridges(self):
        h,w=42,40
        rgb=np.zeros((h,w,3),dtype=np.uint8)+np.array([208,160,130],dtype=np.uint8)
        rgb[4:10,10:29]=[61,34,20]
        rgb[10:19,17]=[173,130,105]  # strand connected to the crown
        rgb[12:18,24]=[173,130,105]  # indistinguishable pigment, not connected
        a=np.zeros((h,w));a[4:10,10:29]=1
        lock=~(a>0)
        q=prelock(Image.fromarray(rgb),{"alpha":a,"lock":lock,"hair":a*.98,"skin":1-a,
            "other":np.zeros_like(a)},dict(x=6,y=10,width=29,height=27))
        self.assertGreater(q["matched"],q["rooted"])
        self.assertAlmostEqual(float(q["alpha"][12,17]),.37,places=2)
        self.assertTrue(np.all(q["alpha"][12:18,24]==0))
        self.assertEqual(np.count_nonzero(lock),h*w-6*19)

    def test_no_crown_gives_no_proposals(self):
        a=np.zeros((42,40));rgb=Image.new("RGB",(40,42),"white")
        q=prelock(rgb,{"alpha":a,"lock":a==0,"hair":a,"skin":1-a,"other":a},dict(x=7,y=9,width=25,height=25))
        self.assertEqual(q["rooted"],0)
        self.assertFalse(q["alpha"].any())

if __name__=="__main__":
    unittest.main()
