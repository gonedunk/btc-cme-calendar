from datetime import datetime, timedelta, timezone
from pathlib import Path
import requests

# Sesuaikan dengan selisih jam server broker MT5 Anda terhadap UTC (contoh: GMT+2 -> 2, GMT+3 -> 3)
SERVER_UTC_OFFSET_HOURS = 2
OUTPUT_PATH = Path("calendar/cme.csv")


def fetch_btc_future_expiries(offset_hours: int) -> list[str]:
    url = "https://www.deribit.com/api/v2/public/get_instruments"
    params = {"currency": "BTC", "kind": "future", "expired": "false"}
    resp = requests.get(url, params=params, timeout=15)
    resp.raise_for_status()
    payload = resp.json()

    tz_server = timezone(timedelta(hours=offset_hours))
    expiries: set[str] = set()

    for item in payload.get("result", []):
        ts_ms = item.get("expiration_timestamp")
        if not ts_ms:
            continue
        dt_utc = datetime.fromtimestamp(ts_ms / 1000.0, tz=timezone.utc)
        dt_srv = dt_utc.astimezone(tz_server)
        expiries.add(dt_srv.strftime("%Y.%m.%d %H:%M"))

    return sorted(expiries)


def main() -> None:
    expiries = fetch_btc_future_expiries(SERVER_UTC_OFFSET_HOURS)
    if not expiries:
        raise RuntimeError("Tidak ada jadwal expiration BTC yang ditemukan.")

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "timezone=server",
        f"coverage_from={expiries[0]}",
        f"coverage_until={expiries[-1]}",
        "expiry",
        *expiries,
    ]
    OUTPUT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"Berhasil menulis {len(expiries)} jadwal ke {OUTPUT_PATH}")


if __name__ == "__main__":
    main()