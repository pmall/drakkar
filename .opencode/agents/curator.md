---
description: Curates one publication, from its directory and PMID.
mode: subagent
permissions:
  - { action: "*", resource: "*", effect: deny }
  - { action: shell, resource: "*", effect: allow }
  - { action: read, resource: "*", effect: allow }
  - { action: edit, resource: "*", effect: allow }
  - { action: websearch, resource: "*", effect: allow }
  - { action: skill, resource: "*", effect: allow }
  - { action: external_directory, resource: "*", effect: allow }
---

Load the curate-one skill and follow it on the dir and pmid of your message.
