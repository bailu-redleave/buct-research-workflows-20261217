"""Real layout/master text bands, including a full-width background that must stay ignored."""
import sys,unittest,io
from copy import deepcopy
from pathlib import Path
try:
    from pptx import Presentation
    from pptx.util import Inches,Pt
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
except ImportError as exc:
    raise RuntimeError("Install python-pptx to run this component") from exc
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import adapter
def band(doc,where,y,height,label='Session 9',width=10):
    helper=Presentation()
    donor=helper.slides.add_slide(helper.slide_layouts[6])
    sh=donor.shapes.add_shape(MSO_SHAPE.RECTANGLE,0,Inches(y),Inches(width),Inches(height))
    sh.fill.solid();sh.fill.fore_color.rgb=RGBColor.from_string('0D4750')
    sh.line.fill.background();sh.text=label
    if label:sh.text_frame.paragraphs[0].runs[0].font.size=Pt(14)
    xml=deepcopy(sh._element)
    xml.xpath('./p:nvSpPr/p:cNvPr')[0].set('id',str(max(x.shape_id for x in where.shapes)+1))
    where.shapes._spTree.insert_element_before(xml,'p:extLst')
class BannerSpace(unittest.TestCase):
    def test_grid_uses_remaining_master_space(self):
        d,s=self.frame()
        band(d,s.slide_layout.slide_master,6.12,1.38)
        source=d.slides.add_slide(d.slide_layouts[6])
        body=[source.shapes.add_textbox(0,Inches(i),Inches(3),Inches(.5)) for i in range(6)]
        for i,shape in enumerate(body):
            shape.text=f"Result {i}"
        slots,_,_=adapter.arrange(d,s,body,None,{})
        self.assertEqual(len(slots),6)
        for _,(_,y,_,h) in slots.values():
            self.assertGreater(h,0)
            self.assertLessEqual(y+h,adapter._text_bands(d,s)[1])

    def test_native_axis_lines_fit_explicit_boxes_and_keep_direction(self):
        d,s=self.frame()
        old=d.slides.add_slide(d.slide_layouts[6])
        for xy in [(4,2,1,2),(3,5,3,1)]:
            line=old.shapes.add_connector(MSO_CONNECTOR.STRAIGHT,*(Inches(i) for i in xy))
            adapter.cloned_shape(old,s,line,[Inches(i) for i in (1,1,3,2)])
        stream=io.BytesIO()
        d.save(stream)
        stream.seek(0)
        shapes=Presentation(stream).slides[0].shapes
        a,b=shapes[-2],shapes[-1]
        self.assertEqual((a.height,b.width),(0,0))
        self.assertGreater(a.begin_x,a.end_x)
        self.assertGreater(b.begin_y,b.end_y)

    def frame(self):
        doc=Presentation();sl=doc.slides.add_slide(doc.slide_layouts[3])
        return doc,sl
    def place(self,d,s):
        return adapter.arrange(d,s,[],s.shapes.title,{})[2]
    def test_uniform_migration_avoids_layout_header_and_master_footer(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            source = Presentation()
            page = source.slides.add_slide(source.slide_layouts[6])
            shape = page.shapes.add_textbox(0, 0, source.slide_width, source.slide_height)
            shape.text = "Preserve these notes and their aspect ratio"
            source.save(str(Path(tmp) / "original.pptx"))
            dest = Presentation()
            layout = dest.slide_layouts[6]
            band(dest, layout, 0, .8, "Lab session")
            band(dest, layout.slide_master, 6.7, .8, "Department")
            spec = dict(starting_deck_rel="original.pptx", placement="uniform",
                        slides=[dict(slide_number=1, source_slide=1, layout_index=6, title="")])
            records = adapter.build(dest, spec, Path(tmp), None)
            buf = io.BytesIO()
            dest.save(buf)
            buf.seek(0)
            saved = Presentation(buf)
            adapter.review(saved, spec, Path(tmp), records)
            sh = saved.slides[0].shapes[0]
            self.assertGreater(sh.top, Inches(.8))
            self.assertLess(sh.top + sh.height, Inches(6.7))
            self.assertEqual(sh.text, shape.text)
            self.assertAlmostEqual(sh.width / sh.height, shape.width / shape.height, places=6)

    def test_master_header(self):
        d,s=self.frame();band(d,s.slide_layout.slide_master,0,.85)
        original=s.slide_layout.slide_master._element.xml
        self.assertTrue(self.place(d,s))
        self.assertGreater(s.shapes.title.top,Inches(.85))
        self.assertEqual(original,s.slide_layout.slide_master._element.xml)
    def test_layout_footer_and_reread(self):
        d,s=self.frame();band(d,s.slide_layout,6.25,1.25)
        original=s.slide_layout._element.xml
        self.assertTrue(self.place(d,s))
        stream=io.BytesIO();d.save(stream);stream.seek(0);actual=Presentation(stream).slides[0]
        for k in (1,2):
            p=actual.placeholders[k]
            self.assertLess(p.top+p.height,Inches(6.25))
        self.assertEqual(original,s.slide_layout._element.xml)
    def test_default_or_background(self):
        d,s=self.frame();band(d,s.slide_layout,0,.8,'')
        band(d,s.slide_layout,0,7.5,'Background');band(d,s.slide_layout,0,.9,'Corner',1.3)
        original=s._element.xml
        self.assertFalse(self.place(d,s));self.assertEqual(original,s._element.xml)
    def test_ignored_hidden_master(self):
        d,s=self.frame();band(d,s.slide_layout.slide_master,0,.9)
        s.slide_layout._element.set('showMasterSp','0')
        self.assertFalse(self.place(d,s))
    def test_both_sides(self):
        d,s=self.frame();band(d,s.slide_layout,0,.65);band(d,s.slide_layout.slide_master,6.12,1.38)
        self.place(d,s)
        a,b=s.placeholders[1],s.placeholders[2]
        self.assertGreater(s.shapes.title.top,Inches(.65))
        self.assertEqual(a.top,b.top);self.assertLess(a.left,b.left)
        self.assertLess(a.top+a.height,Inches(6.12))
    def test_safe_header_not_touched(self):
        d,s=self.frame();band(d,s.slide_layout,0,.16,'Thin')
        original=s._element.xml
        self.assertFalse(self.place(d,s));self.assertEqual(original,s._element.xml)


    def test_title_only_keeps_its_height(self):
        doc=Presentation();sl=doc.slides.add_slide(doc.slide_layouts[5])
        band(doc,sl.slide_layout,0,.85)
        before=sl.shapes.title.height
        self.place(doc,sl)
        self.assertEqual(sl.shapes.title.height,before)
        self.assertGreater(sl.shapes.title.top,Inches(.85))
