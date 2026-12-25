# skills

Public [Agent Skills](https://agentskills.io) by dahdor.

## Available skills

| Skill | Purpose |
| --- | --- |
| `architecture-for-agents` | Design and review code structure for agents: module boundaries, directory layout, abstractions, validation, types, and naming. |
| `moodle` | Interact with any Moodle LMS through its REST API: courses, content, assignments, grades, deadlines, announcements, forums, submissions, and token-authenticated resource downloads. |
| `outlook` | Operate Outlook: read email threads, search mail, stage or resume drafts, reply, forward, and send messages. |
| `teams` | Operate Microsoft Teams: read or send chat messages, watch a conversation for replies, upload or download shared files, and navigate chats or channels. |
| `whatsapp` | Operate WhatsApp: read or send chat messages, capture shared images, and navigate chats or groups. |
| `windows-performance-forensics` | Diagnose and fix stutter, bad frame pacing, or low FPS on Windows using PresentMon captures, CPU-vs-GPU bound analysis, kernel/privileged-time accounting, and commit/paging checks. |

## Install

Install all skills globally:

```bash
bunx skills add dahdor/skills -g
```

Install a single skill:

```bash
bunx skills add dahdor/skills --skill architecture-for-agents -g
bunx skills add dahdor/skills --skill moodle -g
bunx skills add dahdor/skills --skill outlook -g
bunx skills add dahdor/skills --skill teams -g
bunx skills add dahdor/skills --skill whatsapp -g
bunx skills add dahdor/skills --skill windows-performance-forensics -g
```

Update installed skills:

```bash
bunx skills update -g
```
