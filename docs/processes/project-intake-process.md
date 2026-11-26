# Project Intake Process

Document ID: PRC-ENG-001
Version: 1.1.0
Status: active
Owner: Technical Lead
Approver: Project Owner
Effective Date: 2026-07-10
Last Reviewed: 2026-11-26
Next Review: 2027-05-26

## Purpose

This process defines how a new project enters governance under this framework.

## Placement Steps

Before the repository exists, place the work under the [Workspace And Client Structure Standard](../standards/workspace-and-client-structure-standard.md) (STD-ENG-026):

1. For client work, issue the next client number from the owner's register and create the client folder from `templates/workspace/client-start-here.template.md`. For a referral partner, use the partner template instead.
2. Choose the repository tier (public, private or local) and add the register row: name, number, tier, document folder, code folder and live address.
3. Add or update the owner's records-system entry, with links only.
4. Create the repository in its code folder. Add a remote only if the tier is public or private.

## Intake Steps

1. Create the repository or identify the monorepo subproject boundary.
2. Assign project owner and technical lead.
3. Classify project type and initial governance level.
4. Create the required documents from templates.
5. Define environments, testing approach, and release path.
6. Document sensitive data, money flow, or privileged access if applicable.
7. Record any startup exceptions.
8. Enable baseline machine enforcement.
9. Run `automation/workspace_check.py` with the register and clear any difference it reports for the new repository.

## Required Intake Outputs

- `project-control.yaml`
- `README.md`
- architecture overview
- risk register
- deployment guide if deployable
- runbook if operable
- agent controls if agentic

## Baseline Machine Enforcement

At minimum, enable or plan:

- required-file checks
- lint or validation
- test execution where applicable
- secret scanning
- changelog or release record validation
