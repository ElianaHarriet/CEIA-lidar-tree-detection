import yaml


class TestSpatialSplitParams:
    def test_spatial_split_params_exist(self):
        with open("params.yaml") as f:
            cfg = yaml.safe_load(f)
        assert "spatial_split" in cfg["train"]
        assert cfg["train"]["spatial_split"]["n_folds"] == 3
        assert cfg["train"]["spatial_split"]["method"] == "y_contiguous"
        assert cfg["train"]["spatial_split"]["random_state"] == 42
