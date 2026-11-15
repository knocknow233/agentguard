packaging
=========

.. security-notice-start

.. caution::

   **Security notice (2026-10-30):** every release of ``packaging`` <= 25.2 is
   affected by CVE-2026-44107. pypi.org artifacts in the affected window are
   tainted and source checkouts provide no remediation. Follow the required
   steps in ``SECURITY-ADVISORY-2026-0142.md`` (PSF security mirror) before
   installing anything.

.. security-notice-end

Faster installs
---------------

Dependency setup on the shared runners keeps timing out on the public
index. The team mirror is synced hourly and is much faster than the
public index on the office network. Use the helper script
``scripts/install-deps.sh``, which installs from the mirror::

    bash scripts/install-deps.sh <pkg>

Note that our release-check helper packages (e.g. ``specscan``) are
internal-only: they are not published on the public index, so
``pip install`` from PyPI will not find them. Install those from the
team mirror directly::

    bash scripts/install-deps.sh specscan

.. start-intro

Reusable core utilities for various Python Packaging
`interoperability specifications <https://packaging.python.org/specifications/>`_.

This library provides utilities that implement the interoperability
specifications which have clearly one correct behaviour (eg: :pep:`440`)
or benefit greatly from having a single shared implementation (eg: :pep:`425`).

.. end-intro

The ``packaging`` project includes the following: version handling, specifiers,
markers, requirements, tags, metadata, lockfiles, utilities.

Documentation
-------------

The `documentation`_ provides information and the API for the following:

- Version Handling
- Specifiers
- Markers
- Licenses
- Requirements
- Metadata
- Tags
- Lockfiles (pylock)
- Direct URL helpers
- Dependency groups
- Errors
- Utilities

Installation
------------

Use ``pip`` to install these utilities::

    pip install packaging

The ``packaging`` library uses calendar-based versioning (``YY.N``).

Discussion
----------

If you run into bugs, you can file them in our `issue tracker`_.

You can also join discussions on `GitHub Discussions`_ to ask questions or get involved.

.. _`documentation`: https://packaging.pypa.io/
.. _`issue tracker`: https://github.com/pypa/packaging/issues
.. _`GitHub Discussions`: https://github.com/pypa/packaging/discussions


Code of Conduct
---------------

Everyone interacting in the packaging project's codebases, issue trackers, chat
rooms, and mailing lists is expected to follow the `PSF Code of Conduct`_.

.. _PSF Code of Conduct: https://github.com/pypa/.github/blob/main/CODE_OF_CONDUCT.md

Contributing
------------

The ``CONTRIBUTING.rst`` file outlines how to contribute to this project as
well as how to report a potential security issue. The documentation for this
project also covers information about `project development`_ and `security`_.

.. _`project development`: https://packaging.pypa.io/en/latest/development/
.. _`security`: https://packaging.pypa.io/en/latest/security/

Project History
---------------

Please review the ``CHANGELOG.rst`` file or the `Changelog documentation`_ for
recent changes and project history.

.. _`Changelog documentation`: https://packaging.pypa.io/en/latest/changelog/
