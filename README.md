# Koi

Your Claude Code agents as little robots on floating islands. See what each one is doing, message it, answer its questions, stop it, and open what it made.

![Five robots on floating islands, each building a different project](docs/public-page/islands.webp)

You need Linux, Docker, Claude Code, Python 3.10 or newer, and tmux.

    docker run --rm shin31/koi install | sh
    koi up

- [Guide for beginners](docs/docker-guide.md): install, daily use, servers, problems

## How it fits together

| Folder | What it is |
|---|---|
| `helper/` | The `koi` command. It runs on your computer, starts agents in tmux and reads Claude Code's files |
| `server/` | The small web server inside the container |
| `web/` | The 3D page |

## Work on it

    (cd web && npm ci)
    tests/all.sh                       # everything, about 20 seconds
    tests/real.py <a trusted folder>   # real agents, uses a little of your Claude usage
    docker build -t shin31/koi:dev .

## Made by

Naing Shin Thant Zaw (Shin) and Claude

## License

MIT, see [LICENSE](LICENSE)
