"""All the numbers and settings of the economy. Change them here."""
CURRENCY = "🪙"
START_BALANCE = 100                # what new users start with
# daily salary: DAILY_PERCENT % of the balance, but never less than DAILY_MIN (so new players still get something)
DAILY_MIN = 500
DAILY_PERCENT = 4
# streak bonus: every 5th claim the salary is multiplied by a random number from this range,
# every 10th claim (it wins over the 5th) by a number from the second range
DAILY_BONUS_5 = (2, 5)
DAILY_BONUS_10 = (5, 20)
DAILY_COOLDOWN = 8 * 60 * 60       # seconds (every 8 hours)
MAX_AMOUNT = 1_000_000_000         # upper limit for slash number options

# lottery: the winner has this chance that the prize is multiplied by a random number from the range
LOTTERY_BONUS_CHANCE = 0.25
LOTTERY_BONUS_RANGE = (2, 10)

# coinflip
COINFLIP_WIN_CHANCE = 0.60         # 0.50 = fair, 0.60 = you win 6 times out of 10
COINFLIP_MAX_USES = 3              # flips allowed ...
COINFLIP_WINDOW = 12 * 60 * 60     # ... every 12 hours (seconds)

# (english, arabic)
JOBS = [
    ("fixed someone's wifi", "صلّحت واي فاي لواحد"),
    ("delivered pizza", "وصّلت بيتزا"),
    ("walked a neighbour's dog", "مشّيت كلب الجيران"),
    ("washed cars", "غسلت سيارات"),
    ("coded a tiny website", "برمجت موقع صغير"),
    ("sold lemonade", "بعت عصير ليمون"),
    ("helped a friend move", "ساعدت صديق ينقل بيته"),
]

# accepted names for the coin sides (English + Arabic)
SIDE_NAMES = {"heads": "heads", "tails": "tails", "صورة": "heads", "كتابة": "tails"}
SIDE_LABEL = {
    "en": {"heads": "heads", "tails": "tails"},
    "ar": {"heads": "صورة", "tails": "كتابة"},
}

# ---------------------------------------------------------------------------------------------
# STORE (!store / !متجر / /store): levels 0 to 10, level 0 is what everybody starts with
# every list below has 11 numbers: the number at position N is for level N
# ---------------------------------------------------------------------------------------------
MAX_LEVEL = 10

# work: the most you can earn from one work (the least is WORK_MIN_PERCENT % of it)
WORK_MAX_PAY = [200, 500, 1_500, 4_000, 12_000, 40_000, 150_000, 600_000, 3_000_000, 12_000_000, 50_000_000]
WORK_MIN_PERCENT = 25
# work cooldown in minutes: 8 hours at level 0, 4 hours at level 10
WORK_COOLDOWN_MIN = [480, 456, 432, 408, 384, 360, 336, 312, 288, 264, 240]
# the price to REACH that level (level 0 is free)
WORK_PRICE = [0, 1_000, 5_000, 25_000, 100_000, 500_000, 2_500_000, 12_000_000, 60_000_000, 300_000_000, 1_000_000_000]

# luck: coinflip win chance goes from the normal chance (COINFLIP_WIN_CHANCE, or what setluck set)
# up to LUCK_MAX_CHANCE at level 10. Lotteries: a player with max luck is LOTTERY_MAX_WEIGHT times
# more likely to win than a player with no luck (in between it grows evenly).
LUCK_MAX_CHANCE = 0.95
LOTTERY_MAX_WEIGHT = 5
LUCK_PRICE = [0, 10_000, 50_000, 250_000, 1_000_000, 5_000_000, 25_000_000, 100_000_000, 500_000_000, 2_000_000_000, 5_000_000_000]
