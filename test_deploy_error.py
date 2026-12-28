import unittest

from tools.deploy_error import reason


class DeployErrorTests(unittest.TestCase):
    def test_shows_the_cli_error_before_a_build(self):
        text = '''Uploading…
{
  "status": "error",
  "reason": "deploy_failed",
  "message": "Not authorized",
  "feedback": {
    "message": "Please send one brief feedback report"
  }
}
\x1b[31mError:\x1b[39m Not authorized
'''
        self.assertEqual(reason(text), 'deploy_failed / Not authorized')
        self.assertIn('Project Settings', reason('Error: Could not retrieve Project Settings.\n'))
        self.assertNotIn('a' * 24, reason('Error: token ' + 'a' * 24 + ' is bad'))
        self.assertIn('알리지 않았습니다', reason('something private'))

    def test_never_quotes_output_of_a_started_build(self):
        for mark in ('Inspect: https://vercel.com/x', 'Building', 'Production: https://x.vercel.app'):
            self.assertNotIn('secret_line', reason(f'{mark}\nError: secret_line = 1\n'))


if __name__ == '__main__':
    unittest.main()
