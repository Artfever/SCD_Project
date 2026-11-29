// @vitest-environment node
import { readFileSync } from 'node:fs';
import Ajv2020 from 'ajv/dist/2020';
import { expect, test } from 'vitest';
import {
  evidence,
  goVerdict,
  insufficientVerdict,
  noGoVerdict,
  pivotVerdict,
  profile,
  traceRecord,
} from './fixtures';

const schema = (name: string) =>
  JSON.parse(
    readFileSync(new URL(`../../../../contracts/${name}.schema.json`, import.meta.url), 'utf8'),
  ) as object;

test.each([
  ['verdict', [goVerdict, pivotVerdict, noGoVerdict, insufficientVerdict]],
  ['student_profile', [profile]],
  ['evidence_item', evidence],
  ['trace_record', [traceRecord]],
])('%s fixtures match the shared contract', (name, records) => {
  const validate = new Ajv2020({ strict: false, allErrors: true }).compile(schema(name));
  for (const record of records) {
    validate(record);
    expect(validate.errors ?? []).toEqual([]);
  }
});
