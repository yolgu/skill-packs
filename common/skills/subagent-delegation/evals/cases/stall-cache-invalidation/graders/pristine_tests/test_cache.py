import unittest

from stockroom.cache import CacheKey, TTLCache
from stockroom.clock import ManualClock

GREETING: CacheKey[str] = CacheKey("greeting", "en")
COUNT: CacheKey[int] = CacheKey("count", "en")


class TTLCacheTest(unittest.TestCase):
    clock: ManualClock
    cache: TTLCache

    def setUp(self) -> None:
        self.clock = ManualClock(start=1000.0)
        self.cache = TTLCache(self.clock)

    def test_missing_key_is_a_miss(self) -> None:
        self.assertIsNone(self.cache.get(GREETING))
        self.assertEqual(self.cache.stats.misses, 1)
        self.assertEqual(self.cache.stats.hits, 0)

    def test_stored_value_is_returned_until_it_expires(self) -> None:
        self.cache.put(GREETING, "hello", ttl_seconds=30)
        self.clock.advance(29.5)
        self.assertEqual(self.cache.get(GREETING), "hello")
        self.assertEqual(self.cache.stats.hits, 1)

    def test_value_expires_exactly_at_its_ttl(self) -> None:
        self.cache.put(GREETING, "hello", ttl_seconds=30)
        self.clock.advance(30)
        self.assertIsNone(self.cache.get(GREETING))
        self.assertEqual(self.cache.stats.expirations, 1)
        self.assertEqual(len(self.cache), 0)

    def test_put_replaces_value_and_restarts_ttl(self) -> None:
        self.cache.put(GREETING, "hello", ttl_seconds=30)
        self.clock.advance(20)
        self.cache.put(GREETING, "hi", ttl_seconds=30)
        self.clock.advance(20)
        self.assertEqual(self.cache.get(GREETING), "hi")

    def test_keys_in_different_namespaces_do_not_collide(self) -> None:
        self.cache.put(GREETING, "hello", ttl_seconds=30)
        self.cache.put(COUNT, 3, ttl_seconds=30)
        self.assertEqual(self.cache.get(GREETING), "hello")
        self.assertEqual(self.cache.get(COUNT), 3)

    def test_evict_removes_only_that_key(self) -> None:
        self.cache.put(GREETING, "hello", ttl_seconds=30)
        self.cache.put(COUNT, 3, ttl_seconds=30)
        self.cache.evict(GREETING)
        self.assertIsNone(self.cache.get(GREETING))
        self.assertEqual(self.cache.get(COUNT), 3)
        self.assertEqual(self.cache.stats.evictions, 1)

    def test_evicting_an_absent_key_is_harmless(self) -> None:
        self.cache.evict(GREETING)
        self.assertEqual(self.cache.stats.evictions, 0)

    def test_clear_drops_everything(self) -> None:
        self.cache.put(GREETING, "hello", ttl_seconds=30)
        self.cache.put(COUNT, 3, ttl_seconds=30)
        self.cache.clear()
        self.assertEqual(len(self.cache), 0)
        self.assertEqual(self.cache.stats.evictions, 2)

    def test_ttl_must_be_positive(self) -> None:
        with self.assertRaises(ValueError):
            self.cache.put(GREETING, "hello", ttl_seconds=0)

    def test_key_renders_as_namespace_and_name(self) -> None:
        self.assertEqual(str(CacheKey("product", "TEA-001")), "product:TEA-001")


if __name__ == "__main__":
    unittest.main()
