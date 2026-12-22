"""Fast checks with small synthetic examples, no network or private records."""
import json
import os
from pathlib import Path
import sys
import subprocess
import tempfile
import unittest
import zipfile
from unittest.mock import patch

import geopandas as gpd
import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix
from shapely.geometry import box
import xarray as xr

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from ammonia_health import acquisition, config, environment, geography, health
from ammonia_health import paths, publication, satellite, visualization


class Paths(unittest.TestCase):
    def test_find_checkout(self):
        for start in [ROOT, ROOT / 'notebooks']:
            self.assertEqual(paths.repository(start), ROOT)

    def test_run_names(self):
        for name in ['../', 'a/b', '.hidden', '/tmp', '']:
            with self.assertRaises(ValueError):
                paths.workspace(ROOT, name)

    def test_cli_rejects_missing_predecessor(self):
        missing = 'not-an-actual-run-for-the-test'
        self.assertFalse((ROOT / 'outputs/runs' / missing).exists())
        result = subprocess.run(
            [sys.executable, str(ROOT / 'scripts/run_pipeline.py'), '--run-id', missing, '--stages', '4'],
            cwd=ROOT / 'notebooks', text=True, capture_output=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn('Downstream stages', result.stderr)
        self.assertFalse((ROOT / 'outputs/runs' / missing).exists())

    def test_seed_boundaries(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            for stage in range(7):
                path = paths.output(root, stage)
                path.mkdir(parents=True)
                (path / 'evidence').write_text('reference')
            run = paths.prepare(root, 'downstream', seed_before=5)
            self.assertEqual((run / '.prepared').read_text(), 'seeded')
            self.assertTrue((paths.output(run, 4) / 'evidence').is_file())
            self.assertFalse(paths.output(run, 5).exists())
            self.assertFalse(paths.output(run, 6).exists())

    def test_inventory(self):
        result = paths.local_inventory_path('/old/data/phase1/cams_reanalysis/x.nc', ROOT)
        self.assertEqual(result, ROOT / 'data/raw/cams/reanalysis/x.nc')
        with self.assertRaises(ValueError):
            paths.local_inventory_path('data/../../outside', ROOT)

    def test_no_inherited_results(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            for name in ['data/raw/a', 'data/processed/b', 'metadata/study_area_config.json',
                         'outputs/06_publication/manifest.csv']:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('original')
            run = paths.prepare(root, 'sample')
            (run / 'data/raw/a').write_text('new')
            self.assertEqual((root / 'data/raw/a').read_text(), 'original')
            for name in ['data/processed/b', 'metadata/study_area_config.json',
                         'outputs/06_publication/manifest.csv']:
                self.assertFalse((run / name).exists())
            with self.assertRaises(FileExistsError):
                paths.prepare(root, 'sample')

    def test_notebooks(self):
        for stage in range(7):
            path, = (ROOT / 'notebooks').glob(f'{stage:02}_*.ipynb')
            nb = json.loads(path.read_bytes())
            self.assertNotIn('widgets', nb['metadata'])
            for cell in nb['cells']:
                source = ''.join(cell['source'])
                self.assertNotIn('first_approach', source)
                if cell['cell_type'] == 'code':
                    self.assertFalse(cell['outputs'])
                    self.assertIsNone(cell['execution_count'])
                    compile(source, str(path), 'exec')


class Sources(unittest.TestCase):
    def test_study_constants(self):
        self.assertEqual((config.START_YEAR, config.END_YEAR), (2018, 2024))
        self.assertEqual(sum(config.EXPECTED_COUNTS.values()), 177)
        self.assertEqual((config.SEED, config.BOOTSTRAPS, config.MORAN_PERMUTATIONS), (42, 399, 499))
        self.assertEqual((config.MIN_IASI_OBSERVATIONS, config.PRIMARY_PRODUCT), (3, 'am'))

    @patch.dict(os.environ, {'AMMONIA_ACQUIRE': '0'})
    def test_no_placeholder_or_download(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(acquisition, 'ads_client') as client:
            acquisition.acquire_archives(Path(folder))
            with self.assertRaises(FileNotFoundError):
                geography.cams_grid(Path(folder))
            client.assert_not_called()

    def test_cams_request(self):
        self.assertEqual(acquisition.cams_request(2024, 2, ['ammonia'])['area'], [47, 6, 43.5, 14.5])
        self.assertEqual(acquisition.cams_reanalysis_type(2025), 'interim_reanalysis')
        self.assertEqual(acquisition.mass_unit('kg/m³'), 1e9)

    def test_download_adapter(self):
        # A local fixture exercises the direct NetCDF and multi-file ZIP branches.
        for zipped in [True, False]:
            with self.subTest(zipped=zipped), tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                dataset = xr.Dataset(
                    {'nh3': (('time', 'lat', 'lon'), np.ones((744, 2, 2)), {'units': 'ug/m3'})},
                    coords={'lat': [44., 44.1], 'lon': [10., 10.1],
                            'time': pd.date_range('2018-01-01', periods=744, freq='h')})
                source = root / 'fixture.nc'
                dataset.to_netcdf(source)

                def retrieve(dataset_name, request, dest):
                    if zipped:
                        with zipfile.ZipFile(dest, 'w') as archive:
                            archive.write(source, 'nested/source.nc')
                    else:
                        Path(dest).write_bytes(source.read_bytes())

                with patch.dict(os.environ, {'AMMONIA_ACQUIRE': '1'}), patch.object(
                        acquisition, 'ads_client') as client:
                    client.return_value.retrieve.side_effect = retrieve
                    target = acquisition.ensure_grid_source(root)
                    self.assertEqual(acquisition.ensure_grid_source(root), target)
                    client.return_value.retrieve.assert_called_once()
                receipt = json.loads(target.with_name(target.name + '.request.json').read_text())
                self.assertEqual(receipt['sha256'], acquisition.digest(source))
                with self.assertRaisesRegex(ValueError, 'Unexpected CAMS grid'):
                    geography.cams_grid(root)

    def test_iasi_crop(self):
        ds = xr.Dataset({'nh3_total_column_am': (('latitude', 'longitude'), np.ones((3, 3)))},
                        coords={'latitude': [49, 45, 40], 'longitude': [4, 11, 15]})
        self.assertEqual(acquisition.subset_iasi(ds).nh3_total_column_am.shape, (1, 1))
        self.assertIn('202402', acquisition.iasi_url(2024, 2))


class Science(unittest.TestCase):
    def test_intersections(self):
        geo = gpd.GeoDataFrame(dict(istat_code=['019001'], municipality=['A'], province=['CR'],
                                   area_km2=[2.]), geometry=[box(0, 0, 2000, 1000)], crs=3035)
        cells = gpd.GeoDataFrame(dict(cell_id=['x', 'y']), crs=3035,
                                 geometry=[box(0, 0, 500, 1000), box(500, 0, 2000, 1000)])
        mapping, coverage = geography.municipality_weights(geo, cells, 'test')
        np.testing.assert_allclose(sorted(mapping.area_weight), [.25, .75])
        self.assertEqual(coverage.covered_percent.iloc[0], 100)

    def test_edges(self):
        np.testing.assert_allclose(geography.centers_to_edges([3, 1, 2]), [.5, 1.5, 2.5, 3.5])
        with self.assertRaises(ValueError):
            satellite.edges([3, 2])

    def test_spatial_coverage(self):
        values, fractions = environment.area_aggregate(
            [[1, 3], [1, np.nan]], {'W': csr_matrix([[1., 3.]])},
            pd.DataFrame({'area_km2': [4.]}))
        np.testing.assert_allclose(fractions[:, 0], [1, .25])
        self.assertEqual(values[0, 0], 2.5)
        self.assertTrue(np.isnan(values[1, 0]))

    def test_solar_day(self):
        times = pd.date_range('2020-06-30 23:00', periods=41, freq='h')
        values, count = environment.solar_daily(times, np.ones(41))
        self.assertEqual(list(count[0]), [24, 17])
        self.assertTrue(np.isnan(values.iloc[1, 0]))

    def test_weather(self):
        frame = pd.DataFrame(dict(t2m=[273.15], d2m=[273.15], u10=[3.], v10=[4.], blh=[100.]))
        out = environment.derive_weather(frame).iloc[0]
        self.assertEqual((out.temperature_c, out.rh_pct, out.wind_speed, out.ventilation_index),
                         (0., 100., 5., 500.))

    def test_paired_statistics(self):
        metrics = environment.paired_metrics([1, 2, np.nan], [2, 1, 3])
        self.assertEqual((metrics['n'], metrics['bias'], metrics['rmse']), (2, 0., 1.))

    def test_health_scale_and_covariance(self):
        x = np.arange(70.)
        data = pd.DataFrame(dict(value=3 + x * 2, example_exposure=x, x_km=x, y_km=x % 7))
        f, design, fit, _ = health.fit_design(data, 'example', 'unadjusted')
        self.assertAlmostEqual(fit.params.exposure_scaled, 10.)
        cov = health.spatial_covariance(fit, f[['x_km', 'y_km']].to_numpy(), 20)
        np.testing.assert_allclose(cov, cov.T, atol=1e-12)
        with self.assertRaisesRegex(ValueError, 'INSUFFICIENT_N'):
            health.fit_design(data.head(20), 'example', 'unadjusted')

    def test_satellite_screening(self):
        self.assertEqual(satellite.column_factor('molecules/cm2'), 1e-15)
        with self.assertRaises(ValueError):
            satellite.column_factor('ug/m3')
        frame = pd.DataFrame({'value': [1, np.nan], 'area': [94, 6]})
        avg, frac = satellite.weighted_mean(frame, 'value', 'area')
        self.assertTrue(np.isnan(avg))
        self.assertAlmostEqual(frac, .94)

    def test_publication(self):
        self.assertEqual(publication.window('2020-02-20')['period_end'], '2020-03-04')
        self.assertIsNone(visualization.clean_json(float('nan')))
        portable = json.loads(visualization.template('06_portable.json'))
        for cell in portable['cells']:
            if cell['cell_type'] == 'code':
                compile(''.join(cell['source']), 'rebuild', 'exec')


if __name__ == '__main__':
    unittest.main()
