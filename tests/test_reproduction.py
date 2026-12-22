"""Read-only acceptance checks for a locally provisioned full study."""
import json
import os
from pathlib import Path
import sys
import unittest

import numpy as np
import pandas as pd
import rasterio

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from ammonia_health import config, geography, paths, publication
from ammonia_health.acquisition import digest


@unittest.skipUnless(os.getenv('AMMONIA_TEST_RUN'), 'Set AMMONIA_TEST_RUN to an offline study run')
class Reproduction(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        run_parent = Path(os.environ.get('AMMONIA_TEST_PARENT', ROOT)).resolve()
        cls.work = paths.workspace(run_parent, os.environ['AMMONIA_TEST_RUN'])
        if (cls.work / '.prepared').read_text() != 'raw':
            raise ValueError('This test requires a run without --seed')

    def check_tables(self, *files):
        for file in files:
            with self.subTest(file=file):
                ref, new = ROOT / file, self.work / file
                if digest(ref) != digest(new):
                    reader = pd.read_parquet if ref.suffix == '.parquet' else pd.read_csv
                    pd.testing.assert_frame_equal(reader(ref), reader(new), check_exact=False,
                                                  rtol=1e-9, atol=1e-10)

    def test_00_geometry(self):
        _, lon, lat = geography.cams_grid(self.work)
        self.assertEqual((len(lon), len(lat)), (85, 36))
        key = 'data/processed/geography/municipality_to_cams_weights.csv'
        self.check_tables(key)
        sums = pd.read_csv(self.work / key).groupby('istat_code').area_weight.sum()
        self.assertEqual(len(sums), sum(config.EXPECTED_COUNTS.values()))
        np.testing.assert_allclose(sums, 1, atol=.001)

    def test_01_livestock(self):
        folder = self.work / 'data/reference/glw4_2020'
        pairs = sorted(folder.glob('GLW4*_10km.tif'))
        self.assertEqual(len(pairs), 6)
        for raster in pairs:
            self.assertEqual(digest(raster), digest(raster.with_name(raster.name.replace('_10km', '_1km'))))
            with rasterio.open(raster) as src:
                self.assertEqual(src.crs.to_epsg(), 4326)
                np.testing.assert_allclose(src.res, [1/12, 1/12])
        self.check_tables('data/processed/essential_data/glw4_municipal_2020.csv',
                          'data/processed/essential_data/ats_health_indicators.parquet')

    def test_02_exposure(self):
        self.check_tables('data/processed/environmental_integration/municipality_day.parquet',
                          'data/processed/environmental_integration/chemistry_regional_day.parquet',
                          'data/processed/environmental_integration/health_exposure_windows.parquet')
        queue = paths.output(self.work, 2) / 'tables/era5_download_queue.csv'
        self.assertTrue(pd.read_csv(queue).empty)

    def test_03_models(self):
        folder = Path('outputs/03_health_analysis/tables')
        self.check_tables(folder / 'health_model_results.csv',
                          folder / 'primary_health_associations.csv',
                          folder / 'primary_spatial_residual_diagnostics.csv')
        models = pd.read_csv(self.work / folder / 'primary_health_associations.csv')
        self.assertEqual(len(models), 8)
        self.assertTrue(models[['beta', 'q_primary_bh', 'spatial_20_low', 'spatial_20_high',
                                'bootstrap_low', 'bootstrap_high']].notna().all().all())

    def test_04_satellite(self):
        root = paths.output(self.work, 4)
        checks = pd.read_csv(root / 'tables/05_export_checks.csv')
        self.assertTrue(len(checks) and checks.passed.eq(True).all())
        contract = root / 'integration_for_04'
        records = json.loads((contract / 'integration_manifest.json').read_text())['files']
        self.assertGreaterEqual(len(records), 5)
        for row in records:
            self.assertEqual(digest(contract / row['path']), row['sha256'])
        self.check_tables('outputs/04_satellite_validation/tables/iasi_final_suitability.csv',
                          'outputs/04_satellite_validation/tables/iasi_common_sample_scores.csv')

    def test_05_synthesis(self):
        folder = paths.output(self.work, 5) / 'tables'
        checks = pd.read_csv(folder / '04_export_checks.csv')
        self.assertTrue(len(checks) and checks.passed.eq(True).all())
        pages = pd.read_csv(folder / 'publication_export_checks.csv')
        self.assertEqual(len(pages), 5)
        self.assertTrue(pages.drop(columns='page').eq(True).all().all())
        self.check_tables('outputs/05_final_synthesis/tables/prespecified_health_conclusions.csv',
                          'outputs/05_final_synthesis/tables/municipality_fortnight.parquet')

    def test_06_release(self):
        release = paths.output(self.work, 6)
        self.assertEqual(publication.verify_release(release)['pages'], 5)
        for page in (release / 'dashboard/interactive').glob('[0-9]*.html'):
            reference = ROOT / page.relative_to(self.work)
            self.assertTrue(publication.canonical_dashboard(page) ==
                            publication.canonical_dashboard(reference), page.name)
        for key in ['Ammonia_Guide.pdf', 'docs/Ammonia_Environmental_and_Health_Report.pdf']:
            self.assertEqual(digest(release / key), digest(paths.output(ROOT, 6) / key))
