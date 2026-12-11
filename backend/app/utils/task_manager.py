"""
Task manager for background plagiarism analysis
Handles task cancellation and prevents resource abuse
"""

import logging
from typing import Dict, Set
from datetime import datetime, timedelta
import asyncio

logger = logging.getLogger(__name__)


class BackgroundTaskManager:
    """
    Singleton manager for tracking and cancelling plagiarism analysis tasks
    """
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return

        # Track running tasks: {submission_id: asyncio.Task}
        self.running_tasks: Dict[int, asyncio.Task] = {}

        # Track cancelled submission IDs
        self.cancelled_submissions: Set[int] = set()

        self._initialized = True
        logger.info("[TASK_MANAGER] Task Manager initialized")

    def register_task(self, submission_id: int, task: asyncio.Task):
        """Register a new plagiarism analysis task"""
        self.running_tasks[submission_id] = task
        logger.info(f"[TASK_MANAGER] Registered task for submission {submission_id}")

    def unregister_task(self, submission_id: int):
        """Remove task from registry when completed"""
        if submission_id in self.running_tasks:
            del self.running_tasks[submission_id]
            logger.info(f"[TASK_MANAGER] Unregistered task for submission {submission_id}")

        # Clean up from cancelled set after a delay
        if submission_id in self.cancelled_submissions:
            self.cancelled_submissions.discard(submission_id)

    def cancel_task(self, submission_id: int):
        """Cancel a running plagiarism analysis task"""
        if submission_id in self.running_tasks:
            task = self.running_tasks[submission_id]
            if not task.done():
                task.cancel()
                logger.info(f"[TASK_MANAGER] ⛔ Cancelled plagiarism task for submission {submission_id}")
            self.unregister_task(submission_id)

        # Mark as cancelled so the task can check this flag
        self.cancelled_submissions.add(submission_id)

    def is_cancelled(self, submission_id: int) -> bool:
        """Check if a submission's analysis has been cancelled"""
        return submission_id in self.cancelled_submissions

    def get_active_task_count(self) -> int:
        """Get number of currently running plagiarism tasks"""
        return len(self.running_tasks)


# Global singleton instance
task_manager = BackgroundTaskManager()
