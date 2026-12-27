"""Winziger IMAP-Server für Tests (spricht das echte Protokoll, ohne TLS)."""
import re, socketserver, threading

class FakeImap:
    def __init__(self):
        self.mails = {}; self.password = "geheim"; self.folders = {"INBOX"}; self.log = []; self.delay = 0; self.uid_last = False
        outer = self
        class H(socketserver.StreamRequestHandler):
            def handle(self):
                w = lambda s: (self.wfile.write(s if isinstance(s, bytes) else s.encode()), self.wfile.flush())
                w("* OK bereit\r\n")
                while line := self.rfile.readline():
                    tag, _, rest = line.decode().strip().partition(" ")
                    outer.log.append(re.sub(r"(?i)^(login \S+).*", r"\1 ***", rest)); cmd = rest.upper()
                    if cmd.startswith("CAPABILITY"): w("* CAPABILITY IMAP4rev1\r\n" + tag + " OK fertig\r\n")
                    elif cmd.startswith("LOGIN"):
                        w(tag + (" OK fertig\r\n" if outer.password in rest else " NO [AUTHENTICATIONFAILED]\r\n"))
                    elif cmd.startswith("AUTHENTICATE PLAIN"):
                        import base64; w("+ \r\n"); got = base64.b64decode(self.rfile.readline()).decode().split("\0")[2]
                        w(tag + (" OK fertig\r\n" if got == outer.password else " NO [AUTHENTICATIONFAILED]\r\n"))
                    elif cmd.startswith(("EXAMINE", "SELECT")):
                        name = re.search(r'"(.*)"', rest).group(1)
                        w(f"* {len(outer.mails)} EXISTS\r\n* OK [UIDVALIDITY 7] ok\r\n{tag} OK [READ-ONLY]\r\n" if name in outer.folders else f"{tag} NO weg\r\n")
                    elif cmd.startswith("UID SEARCH"):
                        ids = sorted(outer.mails)
                        if m := re.search(r"UID (\d+):\*", rest[4:]):
                            ids = [i for i in ids if i >= int(m[1])] or ids[-1:]
                        w("* SEARCH " + " ".join(map(str, ids)) + f"\r\n{tag} OK fertig\r\n")
                    elif cmd.startswith("UID FETCH"):
                        import time; time.sleep(outer.delay)
                        for uid in map(int, rest.split()[2].split(",")):
                            raw = outer.mails[uid]
                            if "HEADER" in cmd: raw = raw.split(b"\r\n\r\n")[0] + b"\r\n\r\n"
                            pre, post = ("", f" UID {uid}") if outer.uid_last else (f"UID {uid} ", "")
                            w(f"* 1 FETCH ({pre}BODY[] {{{len(raw)}}}\r\n".encode() + raw + f"{post})\r\n".encode())
                        w(f"{tag} OK fertig\r\n")
                    elif cmd.startswith("LOGOUT"): w("* BYE\r\n" + tag + " OK fertig\r\n"); return
                    else: w(tag + " BAD nein\r\n")
        socketserver.ThreadingTCPServer.allow_reuse_address = True
        self.srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), H); self.srv.daemon_threads = True
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
    def add(self, raw): self.mails[max(self.mails, default=0) + 1] = raw
    def close(self): self.srv.shutdown(); self.srv.server_close()
