import unittest

from settlement.fees import processor_fee


class ProcessorFeeTest(unittest.TestCase):
    def test_percentage_plus_fixed_part(self) -> None:
        self.assertEqual(processor_fee(4000, "USD"), 116 + 30)

    def test_half_cent_rounds_like_the_processor_invoice(self) -> None:
        # 2.9% of 25.00 USD is 72.5 cents; the invoice line for such a capture is 1.02.
        self.assertEqual(processor_fee(2500, "USD"), 72 + 30)
        # 2.9% of 35.00 USD is 101.5 cents; the invoice line is 1.32.
        self.assertEqual(processor_fee(3500, "USD"), 102 + 30)

    def test_currency_without_minor_unit(self) -> None:
        self.assertEqual(processor_fee(1500, "JPY"), 54)


if __name__ == "__main__":
    unittest.main()
