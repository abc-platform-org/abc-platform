"""Optional local download of only the public, pinned v22 fixtures."""
import argparse
import hashlib
import urllib.request
from pathlib import Path

from replay import P, cohort

PREFIX = 'https://data.mendeley.com/public-files/datasets/j5ywpd2p27/files/'


def fetch(root, source):
    root.mkdir(parents=True,exist_ok=True)
    for row in cohort(source):
        for arm in ('image','mask'):
            item = row[arm]
            path = root/(row['id']+'-'+arm+'.png')
            def match(b):
                return len(b)==item['bytes'] and hashlib.sha256(b).hexdigest()==item['sha256']
            if path.exists():
                if match(path.read_bytes()):
                    continue
                raise ValueError('LOCAL_RASTER_HASH_MISMATCH')
            url = item['viewUrl']
            if not url.startswith(PREFIX) or not url.endswith('/file_viewed'):
                raise ValueError('NOT_PINNED_PROVIDER')
            req = urllib.request.Request(url,headers={'User-Agent':'ABC-Development-Reference/1.0'})
            with urllib.request.urlopen(req,timeout=30) as r:
                b = r.read(item['bytes']+1)
            if not match(b):
                raise ValueError('DOWNLOAD_HASH_MISMATCH')
            with path.open('xb') as f:
                f.write(b)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('rasters',type=Path)
    a=p.parse_args()
    fetch(a.rasters,P/'sources.v22.json')
