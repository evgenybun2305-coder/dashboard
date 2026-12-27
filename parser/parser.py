import os
import time
from dataclasses import dataclass

import requests
import psycopg2
from psycopg2.extras import execute_values
from psycopg2 import Error


API_URL = "https://api.coingecko.com/api/v3/coins/markets"
PARSER_INTERVAL = 300
COINS_LIMIT = 25


@dataclass
class Coin:
    name: str
    price: str
    percent_1h: str
    percent_24h: str
    percent_7d: str


def database_config():
    """Read database credentials from the process environment."""
    required = ("DB_HOST", "DB_NAME", "DB_USER", "DB_PASSWORD")
    missing = [key for key in required if not os.getenv(key)]
    if missing:
        raise RuntimeError(
            "Missing database environment variables: " + ", ".join(missing)
        )

    return {
        "host": os.environ["DB_HOST"],
        "dbname": os.environ["DB_NAME"],
        "user": os.environ["DB_USER"],
        "password": os.environ["DB_PASSWORD"],
        "connect_timeout": 5,
    }


def fetch_coins():
    """Retrieve the latest market data from the public CoinGecko API."""
    params = {
        "vs_currency": "usd",
        "order": "market_cap_desc",
        "per_page": COINS_LIMIT,
        "page": 1,
        "price_change_percentage": "1h,24h,7d",
    }
    headers = {"User-Agent": "CryptoDashboard/1.0"}

    response = requests.get(
        API_URL, params=params, headers=headers, timeout=20
    )
    response.raise_for_status()

    coins = []
    for item in response.json():
        price_value = item.get("current_price")
        price = f"${price_value}" if price_value is not None else "-"

        def percentage(key):
            value = item.get(key)
            return f"{value:.2f}%" if value is not None else "-"

        coins.append(
            Coin(
                name=item.get("name", "Unknown"),
                price=price,
                percent_1h=percentage("price_change_percentage_1h_in_currency"),
                percent_24h=percentage("price_change_percentage_24h_in_currency"),
                percent_7d=percentage("price_change_percentage_7d_in_currency"),
            )
        )

    return coins


def save_coins_to_db(coins):
    """Store one batch of market data in PostgreSQL."""
    if not coins:
        print("No market data received; nothing to save.")
        return

    rows = [
        (
            coin.name,
            coin.price,
            coin.percent_1h,
            coin.percent_24h,
            coin.percent_7d,
        )
        for coin in coins
    ]
    query = """
        INSERT INTO coins (name, price, percent_1h, percent_24h, percent_7d)
        VALUES %s
    """

    with psycopg2.connect(**database_config()) as connection:
        with connection.cursor() as cursor:
            execute_values(cursor, query, rows)

    print(f"Saved {len(rows)} coin records.")


def main():
    while True:
        try:
            print("Starting market-data collection...")
            coins = fetch_coins()
            save_coins_to_db(coins)
        except (requests.RequestException, Error, RuntimeError) as error:
            # Do not print credentials or full connection strings.
            print(f"Collection cycle failed: {type(error).__name__}: {error}")
        except Exception as error:
            print(f"Unexpected error: {type(error).__name__}: {error}")

        print("Waiting before the next collection cycle.")
        time.sleep(PARSER_INTERVAL)


if __name__ == "__main__":
    main()
