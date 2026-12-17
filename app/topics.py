"""Темы обращений: номер метки Banking77 -> название. Остальные метки считаются other."""
LABELS = {
    11: "card_arrival",
    12: "card_delivery_estimate",
    14: "card_not_working",
    25: "declined_card_payment",
    45: "pending_card_payment",
    53: "reverted_card_payment",
}
TOPICS = [*LABELS.values(), "other"]
