# The deliberate merge conflict (issue #34)

About 15 minutes, both members. The conflict is on one line of the README, so nothing can break.

## 1. Two branches edit the same line

Both start from the same `main`.

```bash
# TahaSohail-Goat
git switch main && git pull
git switch -c docs/34-status-taha
# edit README.md: change the first sentence under "## Status"
git commit -am "docs(readme): describe the status from the product side"
git push -u origin HEAD
gh pr create --title "docs(readme): describe the status from the product side" --body "Part of #34"
```

```bash
# Artfever, from the same main, before the first pull request is merged
git switch main && git pull
git switch -c docs/34-status-artfever
# edit the SAME line in a different way
git commit -am "docs(readme): describe the status from the platform side"
git push -u origin HEAD
gh pr create --title "docs(readme): describe the status from the platform side" --body "Part of #34"
```

## 2. Create the conflict

Review and merge `docs/34-status-taha`. GitHub now shows **This branch has conflicts** on the other
pull request. **Take a screenshot** of that message.

## 3. Resolve it

```bash
# Artfever
git switch docs/34-status-artfever
git fetch origin
git merge origin/main                 # stops with a conflict in README.md
# keep one sentence that says both things, remove the <<<<<<< ======= >>>>>>> lines
git add README.md
git commit                            # keeps the "Merge ..." message
git push
```

Take a screenshot of the conflict markers before editing and of the resolved diff. After the checks
pass, `TahaSohail-Goat` reviews and merges. Put the screenshots in `docs/screenshots/` with one-line
captions and close #34.
