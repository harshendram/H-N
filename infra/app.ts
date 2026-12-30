import * as cdk from "aws-cdk-lib";
import * as amplify from "aws-cdk-lib/aws-amplify";
import * as gateway from "aws-cdk-lib/aws-apigatewayv2";
import { HttpAlbIntegration } from "aws-cdk-lib/aws-apigatewayv2-integrations";
import * as ec2 from "aws-cdk-lib/aws-ec2";
import { Platform } from "aws-cdk-lib/aws-ecr-assets";
import * as ecs from "aws-cdk-lib/aws-ecs";
import * as elb from "aws-cdk-lib/aws-elasticloadbalancingv2";
import * as logs from "aws-cdk-lib/aws-logs";
import * as rds from "aws-cdk-lib/aws-rds";
import * as secrets from "aws-cdk-lib/aws-secretsmanager";

const app = new cdk.App();

// The website, on Amplify's content delivery network. scripts/site.sh builds and uploads it. It has a stack and a region
// of its own, because this AWS account allows only one Amplify app per region. Visitors are served from the nearest edge.
const web = new cdk.Stack(app, "AmendsSite", {
  env: { account: process.env.CDK_DEFAULT_ACCOUNT, region: "us-east-2" },
  description: "Amends: the website",
  synthesizer: new cdk.LegacyStackSynthesizer(), // sends the small template directly, so this region needs no CDK bootstrap
});
cdk.Tags.of(web).add("project", "amends");
const site = new amplify.CfnApp(web, "Site", { name: "amends", platform: "WEB" });
new amplify.CfnBranch(web, "SiteMain", { appId: site.attrAppId, branchName: "main", stage: "PRODUCTION" });
new cdk.CfnOutput(web, "SiteUrl", { value: `https://main.${site.attrDefaultDomain}` });
new cdk.CfnOutput(web, "SiteId", { value: site.attrAppId });

const stack = new cdk.Stack(app, "Amends", {
  env: { account: process.env.CDK_DEFAULT_ACCOUNT, region: "us-east-1" },
  description: "Amends: product recall for AI decisions",
});
cdk.Tags.of(stack).add("project", "amends");

// Tasks sit in public subnets because that needs no NAT gateway. Their security group lets nothing in except
// the load balancer. The load balancer and the database have no public address at all.
const vpc = new ec2.Vpc(stack, "Vpc", {
  availabilityZones: ["us-east-1a", "us-east-1b"],
  natGateways: 0,
  subnetConfiguration: [
    { name: "tasks", subnetType: ec2.SubnetType.PUBLIC, cidrMask: 24 },
    { name: "private", subnetType: ec2.SubnetType.PRIVATE_ISOLATED, cidrMask: 24 },
  ],
});

const database = new rds.DatabaseInstance(stack, "Database", {
  engine: rds.DatabaseInstanceEngine.postgres({ version: rds.PostgresEngineVersion.VER_16 }),
  instanceType: ec2.InstanceType.of(ec2.InstanceClass.T4G, ec2.InstanceSize.SMALL),
  vpc,
  vpcSubnets: { subnetType: ec2.SubnetType.PRIVATE_ISOLATED },
  credentials: rds.Credentials.fromGeneratedSecret("amends", { excludeCharacters: " %+~`#$&*()|[]{}:;<>?!'/@\"\\=^," }),
  databaseName: "amends",
  allocatedStorage: 20,
  storageEncrypted: true,
  backupRetention: cdk.Duration.days(1),
  removalPolicy: cdk.RemovalPolicy.DESTROY,
});

const cluster = new ecs.Cluster(stack, "Cluster", { vpc });
const image = ecs.ContainerImage.fromAsset("..", {
  platform: Platform.LINUX_AMD64,
  target: "api", // without the website, which has an address of its own
  exclude: ["infra", ".venv", ".git", "tests", "docs", "web"],
});
const model = secrets.Secret.fromSecretNameV2(stack, "Model", "amends/azure");
const login = database.secret!;
const environment = {
  DB_HOST: database.dbInstanceEndpointAddress,
  BUDGET_TOTAL_USD: "45", // building the demo on a laptop used part of the 60 dollars
  BUDGET_VISITOR_DAY_USD: "5",
  SITE_URL: process.env.SITE_URL ?? "", // the website lives there. The API has an address of its own, but shows no pages
};
const hidden = {
  DB_PASSWORD: ecs.Secret.fromSecretsManager(login, "password"),
  AZURE_OPENAI_BASE_URL: ecs.Secret.fromSecretsManager(model, "base_url"),
  AZURE_OPENAI_API_KEY: ecs.Secret.fromSecretsManager(model, "api_key"),
  // scripts/deploy.sh sets this if .env holds a key of Adaption Labs. The reviewing agents then ask their models.
  ...(process.env.WITH_ADAPTION && { ADAPTION_API_KEY: ecs.Secret.fromSecretsManager(model, "adaption_key") }),
};
const logGroup = new logs.LogGroup(stack, "Logs", {
  retention: logs.RetentionDays.TWO_WEEKS,
  removalPolicy: cdk.RemovalPolicy.DESTROY,
});

function service(name: string, command: string[] | undefined, cpu: number, port?: number): ecs.FargateService {
  const task = new ecs.FargateTaskDefinition(stack, `${name}Task`, { cpu, memoryLimitMiB: cpu * 2 });
  task.addContainer("main", {
    image,
    command,
    environment,
    secrets: hidden,
    logging: ecs.LogDrivers.awsLogs({ logGroup, streamPrefix: name.toLowerCase() }),
    portMappings: port ? [{ containerPort: port }] : undefined,
    readonlyRootFilesystem: true,
    stopTimeout: cdk.Duration.seconds(10),
  });
  const made = new ecs.FargateService(stack, name, {
    cluster,
    taskDefinition: task,
    desiredCount: 1,
    assignPublicIp: true,
    vpcSubnets: { subnetType: ec2.SubnetType.PUBLIC },
    circuitBreaker: { rollback: true },
    minHealthyPercent: port ? 100 : 0,
  });
  database.connections.allowDefaultPortFrom(made);
  return made;
}

const api = service("Api", undefined, 512, 8000);
service("Worker", ["python", "-m", "amends.worker"], 512);

const balancer = new elb.ApplicationLoadBalancer(stack, "Balancer", {
  vpc,
  internetFacing: false,
  vpcSubnets: { subnetType: ec2.SubnetType.PRIVATE_ISOLATED },
});
const listener = balancer.addListener("Http", { port: 80, open: false });
listener.addTargets("Api", {
  port: 8000,
  protocol: elb.ApplicationProtocol.HTTP,
  targets: [api],
  deregistrationDelay: cdk.Duration.seconds(10),
  healthCheck: { path: "/api/health", interval: cdk.Duration.seconds(15), healthyThresholdCount: 2 },
});

// The only way in to the API: a public HTTPS address, joined to the private load balancer by a VPC link.
const door = new ec2.SecurityGroup(stack, "Door", { vpc, description: "API Gateway VPC link" });
balancer.connections.allowFrom(door, ec2.Port.tcp(80), "API Gateway");
const link = new gateway.VpcLink(stack, "Link", {
  vpc,
  subnets: { subnetType: ec2.SubnetType.PRIVATE_ISOLATED },
  securityGroups: [door],
});
const front = (id: string) => new gateway.HttpApi(stack, id, {
  apiName: "amends",
  // Browsers call the API directly, not through Amplify: behind a proxy, all visitors would share one address and
  // so one daily limit.
  corsPreflight: process.env.SITE_URL ? {
    allowOrigins: [process.env.SITE_URL],
    allowMethods: [gateway.CorsHttpMethod.GET, gateway.CorsHttpMethod.POST],
    allowHeaders: ["content-type"],
    maxAge: cdk.Duration.days(1),
  } : undefined,
  defaultIntegration: new HttpAlbIntegration("Tasks", listener, {
    vpcLink: link,
    // Visitors cannot fake this header, because the gateway always overwrites it.
    parameterMapping: new gateway.ParameterMapping().overwriteHeader(
      "x-visitor",
      gateway.MappingValue.contextVariable("identity.sourceIp"),
    ),
  }),
});
const http = front("Gate"), doors = process.env.KEEP_OLD_DOOR ? [http, front("Http")] : [http];
for (const d of doors) (d.defaultStage!.node.defaultChild as gateway.CfnStage).defaultRouteSettings = { throttlingBurstLimit: 200, throttlingRateLimit: 100 };

new cdk.CfnOutput(stack, "Url", { value: http.apiEndpoint });
new cdk.CfnOutput(stack, "ClusterName", { value: cluster.clusterName });
new cdk.CfnOutput(stack, "TaskSubnets", { value: vpc.publicSubnets.map((s) => s.subnetId).join(",") });
new cdk.CfnOutput(stack, "ApiGroup", { value: api.connections.securityGroups[0]!.securityGroupId });
new cdk.CfnOutput(stack, "ApiTaskFamily", { value: api.taskDefinition.family });
