import unittest

from settlement.fees import processor_fee


class ProcessorFeeTest(unittest.TestCase):
    def test_percentage_plus_fixed_part(self) -> None:
        self.assertAlmostEqual(processor_fee(40.00, "USD"), 1.16 + 0.30)

    def test_currency_without_minor_unit(self) -> None:
        self.assertAlmostEqual(processor_fee(1500.0, "JPY"), 54.0)


if __name__ == "__main__":
    unittest.main()
