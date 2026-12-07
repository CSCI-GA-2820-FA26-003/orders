"""
Persistent Base class for database CRUD functions
"""

import logging
from abc import abstractmethod
from flask_sqlalchemy import SQLAlchemy

logger = logging.getLogger("flask.app")

# Create the SQLAlchemy object to be initialized later in init_db()
db = SQLAlchemy()

MIN_INTEGER = -(2**31)
MAX_INTEGER = 2**31 - 1  # db.Integer is a signed 32-bit PostgreSQL integer


class DataValidationError(Exception):
    """Used for an data validation errors when deserializing"""


######################################################################
#  P E R S I S T E N T   B A S E   M O D E L
######################################################################
class PersistentBase:
    """Base class that adds persistent methods to the models"""

    def __init__(self):
        self.id = None  # pylint: disable=invalid-name

    @abstractmethod
    def serialize(self) -> dict:
        """Convert an object into a dictionary"""

    @abstractmethod
    def deserialize(self, data: dict):
        """Convert a dictionary into an object"""

    def create(self) -> None:
        """Creates the record in the database"""
        logger.info("Creating %s", self)
        # id must be none to generate next primary key
        self.id = None  # pylint: disable=invalid-name
        try:
            db.session.add(self)
            db.session.commit()
        except Exception as error:
            db.session.rollback()
            logger.exception("Error creating record: %s", self)
            raise DataValidationError("Unable to create record") from error

    def update(self) -> None:
        """Updates the record in the database"""
        logger.info("Updating %s", self)
        if not self.id:
            raise DataValidationError("Update called with empty ID field")
        try:
            db.session.commit()
        except Exception as error:
            db.session.rollback()
            logger.exception("Error updating record: %s", self)
            raise DataValidationError("Unable to update record") from error

    def delete(self) -> None:
        """Removes the record from the database"""
        logger.info("Deleting %s", self)
        try:
            db.session.delete(self)
            db.session.commit()
        except Exception as error:
            db.session.rollback()
            logger.exception("Error deleting record: %s", self)
            raise DataValidationError("Unable to delete record") from error

    @classmethod
    def all(cls):
        """Returns all of the records in the database"""
        logger.info("Processing all records")
        return cls.query.all()

    @classmethod
    def find(cls, by_id):
        """Finds a record by it's ID"""
        logger.info("Processing lookup for id %s ...", by_id)
        if isinstance(by_id, int) and not MIN_INTEGER <= by_id <= MAX_INTEGER:
            # No row can have an ID outside the column's range, and the database
            # would reject the query instead of returning nothing.
            return None
        return cls.query.session.get(cls, by_id)
