"""FR167 — where the restore stories' backups go: a Backup toggle in the top bar, Backblaze (cloud storage at a company, what SelfPrivacy
backs up to today) or your own device (a second SelfPrivacy device in your own hands — the story as FR140 / FR161 drew it). Run from
dev-dashboard LAST, after the six step scripts:
    python3 checks/fr167_backup_apply.py docs/diagrams/setup-map.json
    python3 checks/fr167_backup_apply.py --check docs/diagrams/setup-map.json   # writes nothing; exit 1 when the file is not what this writes
The toggle only changes how a restore view LOOKS ("inKey": false — not part of a view's key, so no hidden-in list or layout changes): the
chosen option's `looks` redraw the backup device (Backblaze's storage, its vault with the dated copies still in it) and its `says` reword the
steps' titles and captions. Nothing else in the diagram is touched, so the six step scripts' own --check answers stay the same.
Re-runnable: it replaces the toggle it wrote before, in place."""
import json, os, re, sys

B2_LOOK = {"icon": "b2", "color": "orange", "label": "Backblaze B2\n(a company)"}
LOOKS = {"backupdev": B2_LOOK, "backupdev6": B2_LOOK}   # the backup device of the Tailscale + Cloudflare stories, and of the Direct IPv6 ones
# the restore stories as they read with Backblaze — in this order (the longer phrases first); with your own device they read as written
# (no flag in the caption: a browser breaks a line after a hyphen — the hover help of the choice gives the lines)
B2_BACK = ("You install again from a new stick — the same install line, Backblaze switched on in it: dash finds the server's bucket at "
           "Backblaze B2 and the backups' encryption key in your KeePass database, and the new server joins those backups. Then in the app "
           "(Backups ▸ the newest backup ▸ Restore) the copy of Dec 2 03:00")
W = "You install again, from the backup device: the install light and a copy of the newest backup (Dec 2 03:00)"
W2 = "You install again from the backup device: the install light and a copy of the newest backup (Dec 2 03:00)"
SAYS = [
    # the way back (req 205): the installer comes from your own stick, not out of the storage; the copy comes back from Backblaze once
    # the app restores it — over the internet (and down the VPN tunnel where the server's traffic goes through one)
    [W + " come out of its vault and go back the same way, to where the server stood.",
     B2_BACK + " comes out of the vault and back over the internet, to where the server stood."],
    [W + ", with the KeePass vault inside, come back over the internet to where the server stood.",
     B2_BACK + ", with the KeePass vault inside, comes back over the internet to where the server stood."],
    [W + ", with the KeePass vault inside, come back over the internet and down the tunnel to where the server stood.",
     B2_BACK + ", with the KeePass vault inside, comes back over the internet and down the tunnel to where the server stood."],
    [W + " come back over the internet to where the server stood.",
     B2_BACK + " comes back over the internet to where the server stood."],
    [W + " come back over the internet and down the tunnel to where the server stood.",
     B2_BACK + " comes back over the internet and down the tunnel to where the server stood."],
    [W2 + ", with the KeePass vault inside, come back the same way.",
     B2_BACK + ", with the KeePass vault inside, comes back over the internet."],
    [W2 + " come back the same way, the server is built up again and gets its state back.",
     B2_BACK + " comes back over the internet, and the server gets its state back."],
    # the way out: an upload to Backblaze leaves the server straight over the internet — not through Tailscale or the inbound tunnel
    ["The copy goes through Tailscale over the internet into", "The copy goes over the internet into"],
    ["It goes through the tunnel and Cloudflare over the internet into", "It goes over the internet into"],
    ["It goes through the quick tunnel and Cloudflare over the internet into", "It goes over the internet into"],
    # what is kept: the quotas dash sets (req 205) — not the own device's last three
    ["your SelfPrivacy backup device, which keeps the last three",
     "your storage at Backblaze B2 (a company you pay per stored terabyte; the copy is encrypted on your server before it leaves, so "
     "Backblaze cannot read it), which keeps the newest ones — 7 daily, 4 weekly, 12 monthly and 2 yearly as dash sets it up (the app "
     "can change that)"],
    ["Back up to your backup device", "Back up to Backblaze B2"],
    ["only on your backup device", "only at Backblaze B2"],
    ["from the backup device", "from Backblaze B2"],
    ["your backup device", "Backblaze B2"],
    ["the backup device", "Backblaze B2"],
    ["SelfPrivacy backup device", "Backblaze B2"],
]
TOGGLE = {
    "id": "backup", "label": "Backup", "default": "own", "inKey": False,
    "options": [
        {"value": "b2", "label": "Backblaze", "looks": LOOKS, "says": SAYS,
         "help": "Backblaze B2: cloud storage at a company — where SelfPrivacy backs up to today. dash sets it up from your Backblaze "
                 "master application key (./selfprivacy install … --backup backblaze --keepass <FILE.kdbx>, or ./selfprivacy run backup.backblaze "
                 "for a server that is installed; req 205; the key is kept in that KeePass database): the server's own bucket, a key for that bucket only, a backup every day. The copies are "
                 "encrypted on your server before they leave, so Backblaze keeps them but cannot read them; you pay per stored terabyte "
                 "each month."},
        {"value": "own", "label": "Own device",
         "help": "Your own device: a second SelfPrivacy device in your own hands (at a friend's or your family's home) — free, and nobody "
                 "else holds your copies. Not in SelfPrivacy yet: its API backs up to Backblaze only, so this one is a plan."}],
    "optionsWhen": {"scenario": {"restore": ["b2", "own"]}},
    # FR155: why it reads "— n/a" (hover)
    "naWhy": {"scenario": {s: "Not applicable: only the Restore a backup story keeps backups — choose Scenario › Restore a backup to pick "
                              "where they go." for s in ("first", "reinstall")},
              "text": "Not applicable: this route has no restore story yet, so there is no backup to keep."},
}


def build(d):
    tgs = d["meta"]["toggles"]
    ids = [t["id"] for t in tgs]
    if "backup" in ids:
        tgs[ids.index("backup")] = TOGGLE   # in place: the hash lists the toggles in their order
    else:
        tgs.insert(ids.index("scenario") + 1 if "scenario" in ids else len(tgs), TOGGLE)


def leftovers(d):
    """The restore steps' titles and captions that would still name the device as your own with Backblaze chosen (a step script changed
    its words and SAYS no longer matches them)."""
    out = []
    for s in d.get("steps") or []:
        if "restore" not in ((s.get("showWhen") or {}).get("scenario") or []):
            continue
        for k in ("title", "caption"):
            t = str(s.get(k) or "")
            for a, b in SAYS:
                t = t.replace(a, b)
            if re.search(r"backup device|backup laptop|install light|through Tailscale over|tunnel and Cloudflare over", t):
                out.append(f"{s['id']} {k}: {t[:160]}")
    return out


def dumps(d):
    return json.dumps(d, indent=2, ensure_ascii=False, sort_keys=True) + "\n"


if __name__ == "__main__":
    check = "--check" in sys.argv
    p = [a for a in sys.argv[1:] if a != "--check"][0]
    before = open(p).read()
    d = json.loads(before)
    build(d)
    left = leftovers(d)
    if check:
        same = json.loads(before) == d
        if same and not left:
            print(f"Backup toggle aligned — the Backup choice in {os.path.relpath(p)} is what this script writes, and every restore step "
                  f"reads right with Backblaze.")
            sys.exit(0)
        if not same:
            print(f"Backup toggle drifted — re-run: python3 checks/fr167_backup_apply.py {os.path.relpath(p)}")
        for x in left:
            print(f"  still names your own device with Backblaze chosen — add its words to SAYS: {x}")
        sys.exit(1)
    if left:
        print("these restore steps would still name your own device with Backblaze chosen — add their words to SAYS:")
        for x in left:
            print("  " + x)
        sys.exit(1)
    open(p, "w").write(dumps(d))
    print("Backup toggle written (Backblaze · Own device), after Scenario.")
