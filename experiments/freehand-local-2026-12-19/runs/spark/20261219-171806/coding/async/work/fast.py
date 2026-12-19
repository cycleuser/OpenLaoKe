import threading
import time
import asyncio


async def job(i):
    print(f"done {i}", flush=True)
    await asyncio.sleep(1)


async def run_jobs():
    tasks = [job(i) for i in range(5)]
    await asyncio.gather(*tasks)


if __name__ == "__main__":
    # Use asyncio with a thread pool
    asyncio.run(run_jobs())
