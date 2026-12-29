import * as cdk from "aws-cdk-lib";
import * as cloudfront from "aws-cdk-lib/aws-cloudfront";
import * as origins from "aws-cdk-lib/aws-cloudfront-origins";
import * as ec2 from "aws-cdk-lib/aws-ec2";
import { Platform } from "aws-cdk-lib/aws-ecr-assets";
import * as ecs from "aws-cdk-lib/aws-ecs";
import * as elb from "aws-cdk-lib/aws-elasticloadbalancingv2";
import * as logs from "aws-cdk-lib/aws-logs";
import * as rds from "aws-cdk-lib/aws-rds";
import * as s3 from "aws-cdk-lib/aws-s3";
import * as deploy from "aws-cdk-lib/aws-s3-deployment";
import * as secrets from "aws-cdk-lib/aws-secretsmanager";

const app = new cdk.App();
const stack = new cdk.Stack(app, "Amends", {
  env: { account: process.env.CDK_DEFAULT_ACCOUNT, region: "us-east-1" },
  description: "Amends: product recall for AI decisions",
});
cdk.Tags.of(stack).add("project", "amends");

// Tasks sit in public subnets because that needs no NAT gateway. Their security group lets nothing in except
// the load balancer. The load balancer and the database have no public address at all.
const vpc = new ec2.Vpc(stack, "Vpc", {
  maxAzs: 2,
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
  exclude: ["web", "infra", ".venv", ".git", "bench", "tests", "docs"],
});
const model = secrets.Secret.fromSecretNameV2(stack, "Model", "amends/azure");
const login = database.secret!;
const environment = {
  DB_HOST: database.dbInstanceEndpointAddress,
  BUDGET_TOTAL_USD: "60",
  BUDGET_VISITOR_DAY_USD: "5",
};
const hidden = {
  DB_PASSWORD: ecs.Secret.fromSecretsManager(login, "password"),
  AZURE_OPENAI_BASE_URL: ecs.Secret.fromSecretsManager(model, "base_url"),
  AZURE_OPENAI_API_KEY: ecs.Secret.fromSecretsManager(model, "api_key"),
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
// Only CloudFront reaches the load balancer, over a private link into the VPC.
balancer.connections.allowFrom(ec2.Peer.prefixList("pl-3b927c52"), ec2.Port.tcp(80), "CloudFront");

const site = new s3.Bucket(stack, "Site", {
  blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
  encryption: s3.BucketEncryption.S3_MANAGED,
  enforceSSL: true,
  removalPolicy: cdk.RemovalPolicy.DESTROY,
  autoDeleteObjects: true,
});
const headers = new cloudfront.ResponseHeadersPolicy(stack, "Headers", {
  securityHeadersBehavior: {
    contentSecurityPolicy: {
      contentSecurityPolicy:
        "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'",
      override: true,
    },
    contentTypeOptions: { override: true },
    frameOptions: { frameOption: cloudfront.HeadersFrameOption.DENY, override: true },
    referrerPolicy: { referrerPolicy: cloudfront.HeadersReferrerPolicy.NO_REFERRER, override: true },
    strictTransportSecurity: { accessControlMaxAge: cdk.Duration.days(365), override: true },
  },
});
const cdn = new cloudfront.Distribution(stack, "Cdn", {
  comment: "Amends",
  defaultRootObject: "index.html",
  priceClass: cloudfront.PriceClass.PRICE_CLASS_ALL,
  defaultBehavior: {
    origin: origins.S3BucketOrigin.withOriginAccessControl(site),
    viewerProtocolPolicy: cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
    responseHeadersPolicy: headers,
  },
  additionalBehaviors: {
    "/api/*": {
      origin: origins.VpcOrigin.withApplicationLoadBalancer(balancer, {
        protocolPolicy: cloudfront.OriginProtocolPolicy.HTTP_ONLY,
        readTimeout: cdk.Duration.seconds(60),
      }),
      allowedMethods: cloudfront.AllowedMethods.ALLOW_ALL,
      cachePolicy: cloudfront.CachePolicy.CACHING_DISABLED,
      originRequestPolicy: cloudfront.OriginRequestPolicy.ALL_VIEWER_EXCEPT_HOST_HEADER,
      viewerProtocolPolicy: cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
      responseHeadersPolicy: headers,
      compress: true,
    },
  },
});
new deploy.BucketDeployment(stack, "Upload", {
  sources: [deploy.Source.asset("../web/dist")],
  destinationBucket: site,
  distribution: cdn,
  distributionPaths: ["/index.html"],
});

new cdk.CfnOutput(stack, "Url", { value: `https://${cdn.distributionDomainName}` });
new cdk.CfnOutput(stack, "ClusterName", { value: cluster.clusterName });
new cdk.CfnOutput(stack, "TaskSubnets", { value: vpc.publicSubnets.map((s) => s.subnetId).join(",") });
new cdk.CfnOutput(stack, "ApiGroup", { value: api.connections.securityGroups[0]!.securityGroupId });
new cdk.CfnOutput(stack, "ApiTask", { value: api.taskDefinition.family });
