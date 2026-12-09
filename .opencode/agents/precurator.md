---
description: Pre-curates one batch of publications, from its input and output files.
mode: subagent
permissions:
  - { action: "*", resource: "*", effect: deny }
  - { action: read, resource: "*", effect: allow }
  - { action: edit, resource: "*", effect: allow }
  - { action: skill, resource: "*", effect: allow }
  - { action: external_directory, resource: "*", effect: allow }
---

Load the precurate-one skill and follow it on the input and output files of your message.
