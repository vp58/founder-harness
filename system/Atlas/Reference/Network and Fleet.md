# Network and fleet

The computers that share this folder. One is enough, and with one there is nothing to set up. Add as many as you like: a second Mac at home, a laptop, servers in a cloud.

<!-- computers -->
One computer, this one.
<!-- /computers -->

This table is written by `.harness/bin/harness network`. That is this computer's own copy of the command, so it is safe to run before you have looked at what another computer changed. Change the list with that command, not here.

## How it works

- **One private git repository holds the folder.** Every computer copies its changes there and takes in the others'. Computers never have to reach each other, so home routers, private networks, clouds and sleeping laptops all work the same way.
- **Each computer runs its own jobs.** The list says which computer runs what. No computer logs in to another.
- **A job starts on a computer only after you say yes on that computer.** Being on the list is not enough.
- **Scripts, skills and settings changed on another computer wait for your yes here.** So do `USER.md`, `SOUL.md` and `EA.md`, because they can say what agents may do without asking. Notes, tasks and drafts arrive on their own, except while such a change is waiting: then everything newer waits with it, in both directions: what is written on the waiting computer is not shared either. You get a message on every computer, so say yes or no soon. If every computer is yours alone, join with `--trust-network` to take in everything.
- **Keys and sign-ins stay on the computer they belong to.** They never belong in the shared folder. A sync stops when a file holds a key in a format it knows. It cannot recognize a plain password or every kind of key, so never write one in a note. Give each computer only the accounts its jobs need.
- **A computer's address waits for your yes too.** When it is given or changed on another computer, agents here do not get the new one until you accept it. Which computer runs which job, and which one was taken out, travels at once.
- **A job that failed is told on your other computers as well**, also while its computer waits for your yes to something else.
- **A job can have backups.** One computer runs it. If that computer misses the time, the next one runs it 15 minutes later, once. A job that started and then failed is not run again by a backup, because it may have done half its work: the owner gets a message. A run cut off by a shutdown counts as failed too, and is told when that computer next looks.
- **The same lines changed on two computers?** Nothing is shared until you choose. Sync names the file and keeps both versions, with a draft of each file in `.harness/clash/`.
- **A computer you removed shares nothing more.** If it comes back later, its folder stays as it was, its edits stay on it and its jobs go off. Its folder asks whether it was taken out before it fetches anything, so it downloads nothing new by itself. Taking it off the list does not close the repository to it: until you remove its key there, a person at that computer can still download everything you share. If your notes must stay from it, remove its key first.
- **Two people changed where one job runs?** Two added backups are both kept. When the two choices cannot both be true, the one that was shared first stays, and you get a message with the other one and the line that brings it back. A job is off only when somebody turned it off: when its computer is taken out while another one is added as a backup, the backup keeps it.
- **Two file names that differ only in capitals or accents are not shared.** A Mac cannot hold both. Sync names them, and you rename one.
- **A new folder in the place of an old one starts with nothing allowed.** The old one's schedules go off, and each job waits for a new yes.
- **Pictures, PDFs and big files stay where they are.** A sync leaves out new files that are not text and any new file over 10 MB, and names them. Keep them in `x_System/Attachments/` with a copy in your own cloud drive. A small one that belongs to a skill or template does go along.
- **Agents share this folder only with `network sync`.** It looks through everything that would leave. In Claude Code and Codex, a plain `git push` from this folder is stopped.
- **Every run is claimed in the repository first.** That is what stops two computers doing the same job. A computer that cannot reach the repository does not run its jobs, and tries again each hour for up to 12 hours.
- **A job that never stops, such as a chat listener, lives on one computer.** Move it and it ends on the old computer first. If the old one is switched off, the new one takes over after about 15 minutes.
- **A read-only computer reads the folder and runs no jobs.** Use it for a computer you do not fully trust. One that can write to the repository can also disturb the notes and the record of who ran what, though never your scripts without your yes.
- **Changed a job's time or text, or your time zone?** The other computers it runs on pause it until they have the same version, and you get a message when a run is held up by that. That goes for a job that never stops too.
- **A yes covers what you were shown.** Anything that arrives after the look comes in if it is a note, and waits for its own yes if it is a script or a setting.
- **Agent permissions stay put.** What you allow in Claude Code on one computer (`.claude/settings.local.json`) is never shared with the others.
- **A new computer starts with a look.** After a join it lists every file that differs from its own copy of the release. No job runs there until you accept them.

## What to run

| You want to | Run |
|---|---|
| See every computer, what it runs and what needs you | `.harness/bin/harness network` |
| Go from one computer to several | `.harness/bin/harness network start <empty private git repository> --name studio` |
| Use a git server the check cannot read | The same with `--private`, after you checked that nobody else can open the repository |
| Add a computer or a server | On it, in a Founder Harness clone: `python3 -m founder_harness join <repository> ~/my-company --name server-1` |
| Choose where a job runs | `.harness/bin/harness schedules --enable morning-pulse --on server-1` |
| Give a job a backup | `... --enable morning-pulse --on server-1,studio` |
| Say what a computer is good for | `.harness/bin/harness network set server-1 --label always-on,render` |
| Read and accept changes that wait | `.harness/bin/harness network review`, then `... network accept` |
| Finish after the same lines changed on two computers | Put what you choose in the draft that sync names, then `.harness/bin/harness network resolve` |
| Take a computer out | `.harness/bin/harness network remove server-1`, then delete its key from the repository |
| Go back to one computer | Remove the others first, then on the last one `.harness/bin/harness network remove <its own name>`. Its jobs keep running and nothing is shared any more |

## For agents

- Read the table before you say a file, a job or a computer is missing. A job can live on another computer.
- "Quiet" is not "off". Say when a computer was last heard from, never that it is down.
- Never write a computer's name or address into a skill or script. Give the computer a label and ask `x_System/Scripts/network.py` for that label.
- Never give one computer a login to another. Use an address only when the owner put it in the list.
- `network accept` is the owner's decision. Show what `network review` lists and wait for their yes.
- When sync says the same lines changed on two computers, show the owner both versions of each place and let them choose. Write the choice in the draft, without the marker lines, then run `network resolve`. To let the file go, delete its draft.
