import asyncio
from concurrent.futures import ThreadPoolExecutor

async def main():
    with ThreadPoolExecutor(max_workers=5) as pool:
        futures = [pool.submit(lambda: time.sleep(1)) for _ in range(5)]
        await asyncio.gather(*futures)
    print("done 5")

if __name__ == "__main__":
    asyncio.run(main())
