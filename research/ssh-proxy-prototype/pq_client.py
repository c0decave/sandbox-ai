"""Connects with asyncssh as a client that offers only the post-quantum hybrid, and prints what was negotiated."""
import asyncio, sys, asyncssh

async def one(kex):
    try:
        async with asyncssh.connect("127.0.0.1", int(sys.argv[1]), username="t", known_hosts=None, client_keys=None,
                                    agent_path=None, config=None, password=None, kex_algs=[kex]) as c:
            r = await c.run("echo ok")
            print(kex, "-> negotiated (the only one offered), cipher", c.get_extra_info("send_cipher"), r.stdout.strip())
    except Exception as e:  # noqa: BLE001
        print(kex, "-> refused:", type(e).__name__, e)

async def main():
    for k in ("mlkem768x25519-sha256", "curve25519-sha256", "ecdh-sha2-nistp256", "diffie-hellman-group14-sha256"):
        await one(k)
asyncio.run(main())
