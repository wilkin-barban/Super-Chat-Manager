from pathlib import Path
import runpy
import unittest

R = runpy.run_path(str(Path(__file__).with_name("report-retention.py")))
PATH = Path("/lab/docker-compose.yml")
APP = R["APP"]
ID = "a"*64
HASH = "1"*64
PREV = "sha256:"+"2"*64
NOW = "sha256:"+"3"*64
REDIS = "sha256:"+"4"*64


def identity(service, image, health="healthy", project=APP):
    return "\t".join(("/"+R["SERVICES"][service], ID, image, "running",
                      health, project, service, str(PATH), HASH))


def refs(*values):
    return "\n".join(f"{APP}\t{tag}\t{image}" for tag, image in values)


def fake(*, app=None, app_later=None, redis=None, tags=None, tags_later=None,
         app_hash=HASH, redis_hash=HASH, redis_hash_later=None):
    app = app or identity(APP, NOW)
    redis = redis or identity("redis", REDIS)
    tags = refs(("latest", NOW)) if tags is None else tags
    apps = iter((app, app_later or app))
    histories = iter((tags, tags if tags_later is None else tags_later))
    rc = iter((redis_hash, redis_hash_later or redis_hash))

    def run(*cmd, input_text=None, cwd=None):
        if cmd[:2] == ("container", "inspect"):
            return next(apps) if cmd[-1] == APP else redis
        if cmd[:2] == ("image", "ls") and f"reference={APP}:*" in cmd:
            return next(histories)
        if cmd[0] == "compose":
            if cwd != PATH.parent:
                raise AssertionError("Compose must run from the project directory")
            if cmd[-3:] == ("config", "--format", "json") and input_text is None:
                return '{"services": {}}'
            if (cmd[-5:] == ("--file", "-", "config", "--hash", "*")
                    and input_text == '{"services": {}}'):
                return f"{APP} {app_hash}\nredis {next(rc)}"
        raise AssertionError(f"Unexpected Docker command {cmd}")

    return run


class Retention(unittest.TestCase):
    def test_real_inventory_has_only_latest(self):
        result = R["collect"](PATH, run=fake())
        self.assertEqual(result["current"]["tags"], ["latest"])
        self.assertEqual(result["automation_blockers"], ["no_distinct_rollback_image"])
        self.assertEqual(result["previous_observed_images"], [])
        self.assertFalse(result["deletion_enabled"])

    def test_current_id_is_taken_from_container(self):
        result = R["collect"](PATH, run=fake(tags=refs(("latest", PREV))))
        self.assertEqual(result["current"]["image_id"], NOW)
        self.assertEqual(result["current"]["tags"], [])

    def test_dedup_and_exclude_redis_and_foreign_references(self):
        t = refs(("retention-20261208T100000Z", NOW), ("retention-20261207T100000Z", PREV),
                 ("retention-20261206T100000Z", PREV), ("retention-20260230T100000Z", PREV))
        t += "\nredis\tretention-20261205T000000Z\t" + REDIS
        result = R["collect"](PATH, run=fake(tags=t))
        self.assertEqual(result["previous_observed_images"], [
            {"tag": "retention-20261207T100000Z", "image_id": PREV}])
        self.assertEqual(result["non_policy_tags_preserved"], ["retention-20260230T100000Z"])
        self.assertFalse(result["redis"]["retention_managed"])

    def test_compose_difference_reported_not_applied(self):
        result = R["collect"](PATH, run=fake(app_hash="8"*64))
        self.assertIn("compose_hash_mismatch:" + APP, result["automation_blockers"])
        self.assertTrue(result["redis"]["compose_matches_running"])

    def test_redis_diff_is_separate(self):
        result = R["collect"](PATH, run=fake(redis_hash="9"*64))
        self.assertIn("compose_hash_mismatch:redis", result["automation_blockers"])
        self.assertFalse(result["redis"]["compose_matches_running"])

    def test_declines_unhealthy_or_foreign(self):
        for run in (fake(redis=identity("redis", REDIS, "unhealthy")),
                    fake(app=identity(APP, NOW, project="other"))):
            with self.assertRaisesRegex(ValueError, "salud"):
                R["collect"](PATH, run=run)

    def test_declines_drift_of_container_tags_or_compose(self):
        for run in (fake(app_later=identity(APP, PREV)), fake(tags_later=refs(("latest", PREV))),
                    fake(redis_hash_later="5"*64)):
            with self.assertRaisesRegex(ValueError, "cambió"):
                R["collect"](PATH, run=run)

    def test_accepts_unchanged_redis_after_application_only_deploy(self):
        overlay = Path("/lab/docker-compose.vps.yml")
        app = identity(APP, NOW).replace(str(PATH), f"{PATH},{overlay}")
        redis = identity("redis", REDIS).replace(str(PATH), f"{PATH},{overlay}")
        calls = []

        def run(*cmd, **kwargs):
            if cmd[0] == "compose" and cmd[-2:] == ("--format", "json"):
                calls.append(cmd)
            return original(*cmd, **kwargs)

        original = fake(app=app, redis=redis)
        got = R["collect"](PATH, run=run, overrides=(overlay,))
        self.assertEqual(got["current"]["image_id"], NOW)
        self.assertEqual(len(calls), 2)
        for cmd in calls:
            self.assertEqual(cmd[5:9], ("--file", str(PATH), "--file", str(overlay)))
        unchanged_redis = identity("redis", REDIS)
        got = R["collect"](PATH, run=fake(app=app, redis=unchanged_redis), overrides=(overlay,))
        self.assertTrue(got["redis"]["compose_matches_running"])
        foreign_redis = unchanged_redis.replace(str(PATH), "/another/compose.yml")
        with self.assertRaisesRegex(ValueError, "identidad"):
            R["collect"](PATH, run=fake(app=app, redis=foreign_redis), overrides=(overlay,))
        with self.assertRaisesRegex(ValueError, "identidad"):
            R["collect"](PATH, run=fake(app=app, redis=redis))

    def test_resolution_failure_does_not_fall_back_to_unresolved_hash(self):
        original = fake()

        def run(*cmd, **kwargs):
            if cmd[-3:] == ("config", "--format", "json"):
                raise R["subprocess"].CalledProcessError(1, cmd)
            self.assertNotEqual(cmd[-3:], ("config", "--hash", "*"))
            return original(*cmd, **kwargs)

        with self.assertRaises(R["subprocess"].CalledProcessError):
            R["collect"](PATH, run=run)

    def test_rejects_conflicting_aliases(self):
        with self.assertRaisesRegex(ValueError, "ambiguo"):
            R["collect"](PATH, run=fake(tags=refs(("latest", NOW), ("latest", PREV))))


if __name__ == "__main__":
    unittest.main()
