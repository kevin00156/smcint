"""The tasks of a controller, and which of them runs a program.

A task's settings list the programs it runs, each by its tracking id written
without the dashes. That is the only place a project names a program to run:
in every project read so far, every such name was in the payload of a task
entity and was the id of a program of that project (SPEC 9.1 F48).

Whoever takes a program out of the project has to know, because the IDE,
when it deletes one that a task runs, changes the task and the configuration
with it.
"""
TASK = "NexTask"
TRACKING_ID = "trackingId"


def running(project, entity):
    """The task entities whose settings name this unit."""
    wanted = entity.attributes.get(TRACKING_ID, "").replace("-", "").encode()
    return [task for task in project.top.walk()
            if wanted and task.type == TASK
            and wanted in (project.payload(task) or b"")]
