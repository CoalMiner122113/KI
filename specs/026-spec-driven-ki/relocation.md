# Workspace cutover

Run the inventory from the source checkout with `python3 -m ki.relocate inventory`. It reports current roots, Git state, path consumers, issues and active processes. Review unregistered owners and destination collisions before proceeding. The default destination is `~/Developer/KI` with whole repositories under platform, projects, services, tools and apps. Runtime and signing data remain machine-local.

In a maintenance window, stop the KI hub, close editing sessions using the checkout, and quiesce processes reported against the old roots, including Storylight when running. Record which services were running and their health before stopping them. Use a private recovery directory outside every source and destination. Run `python3 -m ki.relocate rehearse --recovery <new-directory>` to snapshot the checkouts and bindings. Inspect the resulting plan locally. It can contain private machine paths.

Run `python3 -m ki.relocate apply --recovery <directory>` from outside the moving roots using the verified recovery copy of the KI package on PYTHONPATH. Resume an interrupted apply with the same recovery directory. For rollback before resuming work, use `python3 -m ki.relocate rollback --recovery <directory>` from the same stationary package. Retain the backups until validation completes.

Install the hub from its new platform root with `python3 ki_ctl.py install`. Reload affected LaunchAgents from their updated plists, restore previously running services and verify health. Reopen the workspace from the new path. Verify the enrolled phone, a historical project checkpoint, a published tool pin, and the separate Storylight service and app roots. A repeat inventory should report zero moves. Record the results before retiring recovery data.
