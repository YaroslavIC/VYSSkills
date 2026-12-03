import csv,tempfile,unittest
from pathlib import Path
from decimal import Decimal
from quote_bom import load_bom,tiers_for,csv_cell

class QuoteTests(unittest.TestCase):
    def csv_bom(self,folder,rows):
        file=Path(folder)/"bom.csv"
        with file.open("w",encoding="utf-8",newline="") as f:
            w=csv.writer(f);w.writerow(["Designators","MPN","ManufacturerCode","QuantityPerBoard"]);w.writerows(rows)
        return file
    def test_group_exact_manufacturer_and_multiply_boards(self):
        with tempfile.TemporaryDirectory() as tmp:
            file=self.csv_bom(tmp,[["R1","PART","TI",1],["R2","PART","TI",1],["R3","PART","OTHER",1]])
            parts,missing=load_bom(file,2)
            self.assertEqual([p["RequiredQty"] for p in parts],[4,2]);self.assertEqual(missing,[])
    def test_multipart_duplicate_is_not_counted_again(self):
        with tempfile.TemporaryDirectory() as tmp:
            file=self.csv_bom(tmp,[["U1","PART","TI",1],["U1","PART","TI",1]])
            with self.assertRaises(ValueError):load_bom(file,1)
    def test_missing_mpn_is_explicit(self):
        with tempfile.TemporaryDirectory() as tmp:
            parts,missing=load_bom(self.csv_bom(tmp,[["R1","","",1]]),1)
            self.assertEqual(parts,[]);self.assertEqual(len(missing),1)
    def test_overbuy_and_quantity_step(self):
        part={"MPN":"PART","ManufacturerCode":"TI","PNID":"PART (TI)","RequiredQty":1}
        group={"c":"RUR","moq":441,"stocks":[{"n":100,"l":1,"h":100,"m":5,"d":3,"p":[{"l":1,"h":9,"p":100},{"l":10,"h":100,"p":5}]}]}
        rows,best=tiers_for(part,group,Decimal("1"),"TEST")
        self.assertEqual(len(rows),2);self.assertEqual((best["BuyQty"],best["ApproxTotalRUB"]),(10,"50.00"))
    def test_insufficient_independent_stock_is_not_summed(self):
        part={"MPN":"PART","ManufacturerCode":"TI","PNID":"PART (TI)","RequiredQty":8}
        stock={"n":4,"l":1,"h":4,"m":1,"d":3,"p":[{"l":1,"h":4,"p":1}]}
        rows,best=tiers_for(part,{"c":"RUR","stocks":[stock,stock]},Decimal("1"),"TEST")
        self.assertIsNone(best);self.assertTrue(all(not r["CoversRequirement"] for r in rows))
    def test_spreadsheet_formulas_are_literal_in_export(self):
        self.assertEqual(csv_cell("=bad"),"'=bad");self.assertEqual(csv_cell("AD811"),"AD811")
if __name__=="__main__":unittest.main(verbosity=2)
