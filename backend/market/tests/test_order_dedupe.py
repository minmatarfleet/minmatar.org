from django.test import SimpleTestCase

from market.helpers.order_book_sync import dedupe_orders


class DedupeOrdersTest(SimpleTestCase):
    def test_keeps_the_last_copy_of_a_repeated_order(self):
        orders = [
            {"order_id": 1, "price": 10},
            {"order_id": 2, "price": 20},
            {"order_id": 1, "price": 11},
        ]

        result = dedupe_orders(orders)

        self.assertEqual(len(result), 2)
        by_id = {order["order_id"]: order for order in result}
        self.assertEqual(by_id[1]["price"], 11)
        self.assertEqual(by_id[2]["price"], 20)

    def test_leaves_unique_orders_alone(self):
        orders = [{"order_id": 1}, {"order_id": 2}]

        self.assertEqual(dedupe_orders(orders), orders)
