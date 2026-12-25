# Setup: search by meaning (qmd)

Optional. Agents already search this folder by words. qmd also finds notes by meaning: "handling upset customers" finds a note called "Calming down a complaint". It is worth it once you have a few hundred notes. Everything stays on your computer.

qmd is a free, open-source tool by Tobi Lutke: https://github.com/tobi/qmd. It needs Node.js 22 or newer and downloads about 2 GB of models the first time.

## Steps

```bash
npm install -g @tobilu/qmd
cd <your system folder>
qmd collection add . --name notes
qmd embed
```

`embed` reads your notes and builds the index. The first time can take several minutes.

## Check

```bash
qmd status
qmd query "a topic you know you have a note about"
```

## Keep it fresh

New notes are not found until you run:

```bash
qmd update && qmd embed
```

## Let your agent use it

```bash
claude mcp add --scope user qmd -- qmd mcp
```

Start your agent again and ask it to search your notes with qmd.

## Remove it

```bash
claude mcp remove qmd
npm uninstall -g @tobilu/qmd
```

The index is in `~/.cache/qmd/`. Your notes are not changed.
