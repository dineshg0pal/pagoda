import argparse
import html
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from crypto import public_to_address
from rules import CHAIN_NAME
from block import block_hash
from storage import open_chain
from wallet import fmt_amount           # reuse the same PAGODA-unit formatter as the wallet

PAGE_HEAD = """<!doctype html>
<html><head><meta charset="utf-8"><title>Pagoda Explorer</title>
<style>
body { font-family: monospace; margin: 2em; background:#0b0b10; color:#ddd; }
a { color:#8ab4f8; text-decoration:none; }
a:hover { text-decoration:underline; }
table { border-collapse: collapse; width:100%%; margin-top:1em; }
th, td { border-bottom:1px solid #333; padding:6px 10px; text-align:left; }
th { color:#888; font-weight:normal; }
.hash { word-break: break-all; }
h1 { margin-bottom:0; }
.sub { color:#888; margin-top:0; }
</style></head><body>
<h1><a href="/">Pagoda Explorer</a></h1>
<p class="sub">chain: %s</p>
""" % html.escape(CHAIN_NAME)

PAGE_TAIL = "</body></html>"


def render(body):
    return (PAGE_HEAD + body + PAGE_TAIL).encode("utf-8")


def fmt_time(t):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(t)) + " UTC"


class Handler(BaseHTTPRequestHandler):
    db_path = None       # set by main() before the server starts

    def log_message(self, fmt, *a):
        pass              # keep the console quiet; this is a friends' explorer, not production

    def _chain(self):
        storage, chain = open_chain(self.db_path)
        storage.close()
        return chain

    def _send(self, body, status=200):
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        try:
            path = urllib.parse.urlsplit(self.path).path
            segments = [s for s in path.split("/") if s]
            chain = self._chain()
            if not segments:
                self._send(render(self._home(chain)))
            elif segments[0] == "block" and len(segments) == 2 and segments[1].isdigit():
                self._block(chain, int(segments[1]))
            elif segments[0] == "address" and len(segments) == 2:
                self._address(chain, segments[1])
            else:
                self._send(render("<p>Not found.</p>"), status=404)
        except Exception as e:                      # a bad request must never crash the server
            self._send(render("<p>Error: %s</p>" % html.escape(str(e))), status=500)

    def _home(self, chain):
        rows = []
        for b in reversed(chain.blocks[max(1, len(chain.blocks) - 30):]):
            miner = b["transactions"][0]["receiver"] if b["transactions"] else "-"
            reward = fmt_amount(b["transactions"][0]["amount"]) if b["transactions"] else "0"
            rows.append(
                "<tr><td><a href='/block/%d'>%d</a></td><td>%s</td><td>%d</td>"
                "<td>%d</td><td><a href='/address/%s'>%s&hellip;</a></td><td>%s</td></tr>"
                % (b["index"], b["index"], fmt_time(b["time"]), len(b["transactions"]) - 1,
                   b["difficulty"], html.escape(miner), html.escape(miner[:10]), reward)
            )
        return (
            "<p>Height: %d &nbsp; Total work: %d</p>"
            "<table><tr><th>Block</th><th>Time</th><th>Txs</th>"
            "<th>Difficulty</th><th>Miner</th><th>Reward</th></tr>%s</table>"
            % (chain.height, chain.total_work, "".join(rows))
        )

    def _block(self, chain, index):
        if not 0 <= index <= chain.height:
            self._send(render("<p>No such block.</p>"), status=404)
            return
        b = chain.blocks[index]
        rows = []
        for i, t in enumerate(b["transactions"]):
            if i == 0:
                rows.append(
                    "<tr><td>reward</td><td>-</td><td><a href='/address/%s'>%s</a></td>"
                    "<td>%s</td><td>-</td></tr>"
                    % (html.escape(t["receiver"]), html.escape(t["receiver"]), fmt_amount(t["amount"]))
                )
            else:
                sender = public_to_address(t["sender"])
                rows.append(
                    "<tr><td>payment</td><td><a href='/address/%s'>%s</a></td>"
                    "<td><a href='/address/%s'>%s</a></td><td>%s</td><td>%s</td></tr>"
                    % (html.escape(sender), html.escape(sender), html.escape(t["receiver"]),
                       html.escape(t["receiver"]), fmt_amount(t["amount"]), fmt_amount(t["fee"]))
                )
        body = (
            "<h2>Block %d</h2>"
            "<p>Time: %s<br>Difficulty: %d<br>Nonce: %d<br>"
            "Previous block: <a href='/block/%d'>%d</a><br>"
            "Hash: <span class='hash'>%s</span></p>"
            "<table><tr><th>Type</th><th>From</th><th>To</th><th>Amount</th><th>Fee</th></tr>%s</table>"
            % (b["index"], fmt_time(b["time"]), b["difficulty"], b["nonce"],
               max(0, b["index"] - 1), max(0, b["index"] - 1),
               html.escape(block_hash(b)), "".join(rows))
        )
        self._send(render(body))

    def _address(self, chain, addr):
        balance = chain.balances.get(addr, 0)
        rows = []
        for b in chain.blocks[1:]:
            for i, t in enumerate(b["transactions"]):
                if i == 0:
                    if t["receiver"] == addr:
                        rows.append((b["index"], "mined", fmt_amount(t["amount"]), "-"))
                    continue
                sender = public_to_address(t["sender"])
                if sender == addr:
                    rows.append((b["index"], "sent", fmt_amount(t["amount"] + t["fee"]), t["receiver"]))
                elif t["receiver"] == addr:
                    rows.append((b["index"], "received", fmt_amount(t["amount"]), sender))
        trs = "".join(
            "<tr><td><a href='/block/%d'>%d</a></td><td>%s</td><td>%s</td><td>%s</td></tr>"
            % (i, i, kind, amt, html.escape(other)) for i, kind, amt, other in rows
        )
        body = (
            "<h2>Address</h2><p class='hash'>%s</p>"
            "<p>Balance: %s PAGODA</p>"
            "<table><tr><th>Block</th><th>Type</th><th>Amount</th><th>Other party</th></tr>%s</table>"
            % (html.escape(addr), fmt_amount(balance), trs)
        )
        self._send(render(body))


def make_server(db_path, host="127.0.0.1", port=8080):
    Handler.db_path = db_path
    return ThreadingHTTPServer((host, port), Handler)


def main(argv=None):
    p = argparse.ArgumentParser(description="Pagoda block explorer")
    p.add_argument("--db", default=str(Path.home() / ".pagoda" / "chain.db"))
    p.add_argument("--port", type=int, default=8080)
    args = p.parse_args(argv)
    server = make_server(args.db, port=args.port)
    print("Pagoda explorer running at http://127.0.0.1:%d" % args.port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
