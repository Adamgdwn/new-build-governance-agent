# Workspace And Client Structure Standard

Document ID: STD-ENG-026
Version: 1.0.0
Status: active
Owner: Project Owner
Approver: Project Owner
Effective Date: 2026-11-26
Last Reviewed: 2026-11-26
Next Review: 2027-05-26

## Purpose

The Repository And Naming Standard (STD-ENG-017) says what goes inside a repository. This standard says where each piece of work lives: where a repository sits on disk, how its name matches the business folder it belongs to, whether it gets a remote, where scratch files go, and how a new build or client is registered. It applies on every computer the owner works from, so the same work is found in the same place on each.

This repository is public, so this standard states general rules only. Real client names, numbers, folder paths and the list of repositories belong in the owner's private register.

## The Four Homes

Every piece of work has exactly one home, chosen by what it is:

| Home | Holds | Does not hold |
|---|---|---|
| Synced document storage (for example OneDrive or SharePoint) | Business documents: plans, proposals, agreements, meeting notes, deliverables, release records | Code, Git repositories, dependency folders (`node_modules`, `.venv`), build output, scratch files, browser-automation output |
| Code root on each computer | Repository checkouts, and the scratch mirror described below | Business documents of record |
| Git host (for example GitHub) | Repositories, by the tier rule below | Work that has no reason to leave the computer |
| Operating system (the owner's records system) | Records and links to the other three | Copies of documents or code |

Why: synced storage copies every file to every computer and to the cloud. Git and package-manager churn makes that slow and can trip its mass-deletion guard. Moving code between computers is the Git host's job, or a direct transfer, not the sync client's.

## The Scratch Mirror

When a task lives in a document folder, its scripts, intermediate data, renders and builds go in a mirror of that folder's path under the code root:

```text
<code root>/05. Business Builds/<account>/<same path as in document storage>
```

`<account>` names the document storage account the task belongs to. Only the finished deliverable is saved back into the document folder.

## Rules By Business

Each business, employer or personal area is named once in the register with:

- its document home;
- where its code lives (a Git host, or local only);
- whether the operating system shows it (records and links, a link only, or not shown).

Code written for an employer, and personal or family work, is kept **local only** unless the owner decides otherwise. It is committed to Git on the computer and covered by the computer's backup.

## The Remote Rule (Git Host Tiers)

A repository belongs to one of three tiers. The tier is recorded in the register.

| Tier | Use it for | Remote |
|---|---|---|
| Public | Work the owner wants to share | Public repository on the Git host |
| Private | Sites that deploy from the Git host, and client code that will be handed over to the client | Private repository on the Git host |
| Local | Everything else | None. Git on the computer, protected by the computer's backup |

Rules:

- The Git host is not the backup. Local Git plus a verified computer backup is the redundancy for local-tier work.
- A site that deploys from a hosting service's own Git host, rather than from the main Git host, is private tier; its remote is that service. Record the service in the register.
- Moving a repository to a lower tier does not delete its remote. Deleting a remote repository is its own decision, made by the owner for that repository.
- Never put a secret in a repository of any tier.

## Business Document Folders

### Client folder

```text
07. Clients/NN. Organization Name/
    00 - Start Here.md            state, next action, owner, links to the records-system entry, repository and live site
    01. Research
    02. Email and Meetings
    03. Proposals and Agreements  added when a proposal is first drafted
    04. Deliverables              added when work is first delivered
    05. Build Records             only where there is a build: release records, not a copy of the repository's documents
    99. Archive
```

- Folders are named for the organization, not a person.
- `NN` is issued once, in order, and never reused, even when a client is archived.
- Folders `03` to `05` are created when they are first needed, not in advance.
- Family members and favours are personal work, not clients.

### Partner folder

A referral partner introduces clients and is not one:

```text
08. Partners and Referral Channels/NN. Partner Name/
    00 - Start Here.md            what the partner does, contacts, next action
    01. Meetings
    02. Introductions             one dated line per business introduced, with the outcome
    99. Archive
```

Each business a partner introduces gets its own client folder, whose Start Here carries a `Source:` line naming the partner, so the partner's results can be counted.

Templates for both Start Here files are in `templates/workspace/`.

### Dated documents

Name dated documents `YYYY-MM-DD - Type - Title.md`, for example `2026-11-27 - Meeting - Kick-off.md`.

## Code Layout

The same layout is used on every computer:

```text
<code root>/
    01. Work Tracking
    02. Standards and Tools       governance source, coding practices, transfer tools
    03. Websites                  the owner's own sites
    04. Client Builds             NN. Organization Name/<repository>, matching the client folder
    05. Business Builds           the scratch mirror, and local-only employer code
    06. Applications              the owner's products
    07. Agents and Internal       agents and internal tools
    08. Personal Projects         personal and family builds
    99. Archive                   retired work, kept read-only
```

- A client build sits in `04. Client Builds/NN. Organization Name/`, using the same `NN` and name as its client folder, so the two are found together.
- The repository folder itself keeps its repository name (`kebab-case`, STD-ENG-017).
- A folder is never moved, renamed or deleted while an agent session is working in it.
- Category folders may carry a numeric prefix. The New Build tools ignore the prefix when they look for a folder (`automation/workspace_paths.py`).

## Registering New Work

When a new client or build starts, in this order:

1. Issue the next client number from the register.
2. Create the client or partner folder from the template.
3. Add the register row: name, number, tier, document folder, code folder, live address.
4. Add or update the records-system entry, with links only.
5. Create the repository in its code folder. Add a remote only if its tier is public or private.
6. Run the workspace check.

The intake process (PRC-ENG-001) and the project setup checklist carry these steps.

## The Workspace Check

`automation/workspace_check.py` lists every Git repository under the code root with its branch, remote, uncommitted files and unpushed commits. Given the private register, it also reports:

| Finding | Meaning |
|---|---|
| `not-in-register` | A repository on disk that the register does not list |
| `missing-on-disk` | A registered repository not on this computer |
| `missing-remote` | Public or private tier, but no remote |
| `unexpected-remote` | Local tier, but it has a remote |
| `uncommitted` | Changed or new files not committed |
| `unpushed` | Commits that no remote holds |
| `git-in-synced-folder` | A repository inside a folder the register marks `no_git`, such as synced storage |
| `unreadable` | Git could not read the repository |

Folders listed under `local_only` in the register, such as employer and personal code, are treated as local tier by decision. A repository with its own register entry keeps that entry's tier, even inside a `local_only` folder.

The check is read-only. It never fetches, so behind counts are as of each repository's last fetch. It exits 0 when there are no differences, 1 when there are, and 2 when it cannot run.

```bash
python3 automation/workspace_check.py --register /path/to/private/register.toml
python3 automation/workspace_check.py --root ~/code --json
```

Run it monthly, and when a new client or build starts.

The register file format is described at the top of `automation/workspace_check.py`. Keep the register out of this repository.

## Related Standards

- [Repository And Naming Standard](repository-and-naming-standard.md) (STD-ENG-017): names and structure inside a repository.
- [Security And Secrets Standard](security-and-secrets-standard.md): secrets never enter a repository of any tier.
- [GitHub Resource Efficiency Standard](github-resource-efficiency-standard.md): what belongs in a repository at all.
