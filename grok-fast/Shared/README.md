# Tag Aggregation Service Analysis and Greenfield Replacement

## Overview
This document analyzes the legacy tag aggregation service and presents a greenfield replacement design.

## How to Run/Interpret
1. **Setup**: Run `setup.sh` in grok-fast directory
2. **Test Legacy**: Run `pytest` in issue_project
3. **Test Greenfield**: Run `run_tests.sh` in grok-fast
4. **Compare**: Run `run_all.sh` in Shared directory
5. **Interpret Results**: Check compare_report.md for differences

## Limits
- Stateless service, no persistence
- Single endpoint for tag aggregation
- No authentication/authorization

## Rollout Strategy
See compare_report.md for detailed rollout plan.