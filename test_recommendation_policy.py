import random
import unittest
from recommendation_policy import (
    AI_MODES, CATEGORY_LABELS, allowed_places, effective_preferences,
    date_flow_valid, mode_selection_error, score_mode_order, sequence_label,
)

class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.categories=list(CATEGORY_LABELS)
        self.pool=[{'id':f'{i}', 'category':self.categories[i%len(self.categories)]} for i in range(75)]

    def test_exclusion_400_random_settings(self):
        rng=random.Random(20261202)
        for _ in range(400):
            banned=set(rng.sample(self.categories,rng.randint(0,4)))
            candidates=allowed_places(self.pool,banned)
            self.assertTrue(all(p['category'] not in banned for p in candidates))
            shortlist=rng.sample(candidates,min(10,len(candidates))) if candidates else []
            self.assertIsNone(mode_selection_error(shortlist,'balanced',banned))
            self.assertTrue(set(p['category'] for p in shortlist).isdisjoint(banned))

    def test_conflict_priority(self):
        mapping={'戶外散步':'park','室內展覽':'museum','咖啡廳':'cafe'}
        desired,conflicts=effective_preferences(['戶外散步','咖啡廳'],mapping,{'park'})
        self.assertEqual(desired,{'cafe'})
        self.assertEqual(conflicts,{'park'})

    def test_modes_120_synthetic_rank_comparisons(self):
        rng=random.Random(17)
        for _ in range(120):
            c=rng.randint(600,1300); t=rng.randint(10,90)
            cheap=[{'category':'park'},{'category':'park'}]
            expensive=[{'category':'cafe'},{'category':'museum'}]
            self.assertLess(score_mode_order(cheap,t+5,c-100,'budget',set(),0,0),
                            score_mode_order(expensive,t,c,'budget',set(),0,0))
            self.assertLess(score_mode_order(cheap,t-5,c+100,'route',set(),0,0),
                            score_mode_order(expensive,t,c,'route',set(),0,0))
            self.assertLess(score_mode_order(expensive,t,c,'variety',set(),0,0),
                            score_mode_order(cheap,t,c,'variety',set(),0,0))

    def test_date_flow_200_valid_and_invalid(self):
        for _ in range(200):
            ok=[{'category':'cafe'},{'category':'museum'},{'category':'restaurant'}]
            bad=[{'category':'park'},{'category':'museum'},{'category':'restaurant'}]
            self.assertTrue(date_flow_valid(ok))
            self.assertIsNone(mode_selection_error(ok,'date_flow',set(),True))
            self.assertIsNotNone(mode_selection_error(bad,'date_flow',set(),True))
            self.assertIn('咖啡廳',sequence_label(ok))

    def test_mode_labels(self):
        self.assertEqual(len(AI_MODES),5)
        self.assertEqual(len(CATEGORY_LABELS),5)

if __name__=='__main__': unittest.main()
