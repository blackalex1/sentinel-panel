import asyncio
import logging
import os
import sys

base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, base_dir)

logging.basicConfig(level=logging.DEBUG, format="%(asctime)s [%(levelname)s] %(message)s")

from backend.infra.proxy_rotator import SocksProxyRotator


async def main():
    rotator = SocksProxyRotator()
    print("\n--- Testing Go Failover Rotator Live ---")
    proxy_url = await rotator.get_working_proxy()
    print(f"Rotator Result: {proxy_url}")
    rotator.stop_tunnel()


if __name__ == "__main__":
    asyncio.run(main())
