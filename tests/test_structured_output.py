import json
import unittest
from unittest.mock import Mock, patch
from pydantic import BaseModel, ValidationError
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda
from core.structured_output import build_structured_model, invoke_structured


class SQLResponse(BaseModel):
    sql: str


class StructuredOutputTests(unittest.TestCase):
    def test_provider_schema_and_local_validation(self):
        llm = Mock()
        llm.bind.return_value = RunnableLambda(lambda _: AIMessage(content='{"sql":"SELECT 1"}'))
        result = build_structured_model(llm, SQLResponse).invoke('question')
        self.assertEqual(result.sql, 'SELECT 1')
        config = llm.bind.call_args.kwargs['response_format']
        self.assertEqual(config['type'], 'json_schema')
        self.assertTrue(config['json_schema']['strict'])
        self.assertFalse(config['json_schema']['schema']['additionalProperties'])

    def test_wrong_field_type_rejected(self):
        llm = Mock()
        llm.bind.return_value = RunnableLambda(lambda _: AIMessage(content='{"sql":123}'))
        with self.assertRaises(ValidationError):
            build_structured_model(llm, SQLResponse).invoke('question')

    @patch('core.structured_output.time.sleep')
    def test_format_failure_is_retried_and_recorded(self, _sleep):
        chain = Mock()
        chain.invoke.side_effect = [json.JSONDecodeError('invalid', '', 0), SQLResponse(sql='SELECT 1')]
        attempts = []
        self.assertEqual(invoke_structured(chain, {}, attempts=attempts).sql, 'SELECT 1')
        self.assertEqual([a['status'] for a in attempts], ['format_error', 'success'])

    @patch('core.structured_output.time.sleep')
    def test_retry_limit(self, _sleep):
        chain = Mock()
        chain.invoke.side_effect = json.JSONDecodeError('invalid', '', 0)
        with self.assertRaises(json.JSONDecodeError):
            invoke_structured(chain, {})
        self.assertEqual(chain.invoke.call_count, 3)

    def test_configuration_error_not_retried(self):
        chain = Mock()
        chain.invoke.side_effect = RuntimeError('invalid API key')
        with self.assertRaises(RuntimeError):
            invoke_structured(chain, {})
        self.assertEqual(chain.invoke.call_count, 1)

    @patch('core.structured_output.time.sleep')
    def test_provider_format_error_retried(self, _sleep):
        error = RuntimeError('format failed')
        error.body = {'error': {'code': 'json_validate_failed'}}
        chain = Mock()
        chain.invoke.side_effect = [error, SQLResponse(sql='SELECT 1')]
        self.assertEqual(invoke_structured(chain, {}).sql, 'SELECT 1')


if __name__ == '__main__':
    unittest.main()
