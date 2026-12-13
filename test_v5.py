import unittest
from baego_features_v5 import matching_preferences, normalized_preferences, best_fitting_places

class FeatureTests(unittest.TestCase):
    def test_aliases(self):
        self.assertEqual(normalized_preferences(['咖啡廳', '甜點', '藝文展覽', '美食', '戶外散步']), {'cafe','dessert','art','food','nature'})
    def test_dessert_does_not_match_all_cafes(self):
        self.assertEqual(matching_preferences({'category':'cafe','name':'普通咖啡店'}, ['甜點']), set())
        self.assertEqual(matching_preferences({'category':'cafe','name':'冰淇淋甜點店'}, ['甜點']), {'dessert'})
    def test_local_favorites_first(self):
        ps=[{'id':'1','name':'咖啡廳','category':'cafe','fit':1}, {'id':'2','name':'蛋糕店','category':'cafe','fit':8}]
        self.assertEqual(best_fitting_places(ps, ['甜點'], ['2'])[0]['id'], '2')
    def test_shopping_does_not_match_sea(self):
        self.assertFalse(matching_preferences({'category':'shopping','name':'商場'}, ['海景']))

if __name__=='__main__': unittest.main()
