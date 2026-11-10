"""Code release of ProjectEEG (from 4.4.2 on; 4.4.3: technical fixes, docs/CHANGELOG.md).

config.py and data_io.py are part of the key of every finished evaluation unit (stages.CORE_MODULES): any byte changed
in them makes every unit of the locked v4.4.0 analysis count as unfinished. From release 4.4.2 they stay byte-identical
to release 4.4.0, so the release number lives here. Importing this module sets config.CODE_RELEASE, which still reads
"4.4.0" in config.py. The release is a label: it is not part of CONFIG and changes no result.
"""
import config

CODE_RELEASE = "4.4.3"
config.CODE_RELEASE = CODE_RELEASE
