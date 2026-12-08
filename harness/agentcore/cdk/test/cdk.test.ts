import { mkdtempSync, mkdirSync, rmSync, writeFileSync } from 'fs';
import { tmpdir } from 'os';
import { join } from 'path';
import * as cdk from 'aws-cdk-lib';
import { Template } from 'aws-cdk-lib/assertions';
import { AgentCoreStack } from '../lib/cdk-stack';

// The construct looks for an agentcore/ project above the working directory. That project is generated
// locally and git-ignored, so the test brings its own instead of depending on it being there.
let projectDir: string;
let savedInitCwd: string | undefined;

beforeAll(() => {
  projectDir = mkdtempSync(join(tmpdir(), 'agentcore-test-'));
  mkdirSync(join(projectDir, 'agentcore'));
  writeFileSync(join(projectDir, 'agentcore', 'agentcore.json'), '{}');
  savedInitCwd = process.env.INIT_CWD;
  process.env.INIT_CWD = projectDir;
});

afterAll(() => {
  process.env.INIT_CWD = savedInitCwd;
  rmSync(projectDir, { recursive: true, force: true });
});

test('AgentCoreStack synthesizes with empty spec', () => {
  const app = new cdk.App();
  const stack = new AgentCoreStack(app, 'TestStack', {
    spec: {
      name: 'testproject',
      version: 1,
      managedBy: 'CDK' as const,
      runtimes: [],
      memories: [],
      credentials: [],
      evaluators: [],
      onlineEvalConfigs: [],
      configBundles: [],
      policyEngines: [],
      payments: [],
      agentCoreGateways: [],
      mcpRuntimeTools: [],
      unassignedTargets: [],
      datasets: [],
      knowledgeBases: [],
    },
  });
  const template = Template.fromStack(stack);
  template.hasOutput('StackNameOutput', {
    Description: 'Name of the CloudFormation Stack',
  });
});
