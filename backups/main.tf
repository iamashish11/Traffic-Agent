provider "aws" {
  region = "ap-south-1"
}

# Pulls the Antigravity IDE's current AWS execution role
data "aws_caller_identity" "current" {}

# 1. Raw Document Storage
resource "aws_s3_bucket" "traffic_rules" {
  bucket_prefix = "agentic-rag-traffic-rules-"
}

# 2. Bedrock Knowledge Base IAM Role
resource "aws_iam_role" "bedrock_kb" {
  name = "BedrockKnowledgeBaseRole"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "bedrock.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy" "bedrock_kb_policy" {
  name = "BedrockKBPolicy"
  role = aws_iam_role.bedrock_kb.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["bedrock:InvokeModel"]
        Resource = ["arn:aws:bedrock:ap-south-1::foundation-model/amazon.titan-embed-text-v2:0"]
      },
      {
        Effect = "Allow"
        Action = ["s3:GetObject", "s3:ListBucket"]
        Resource = [
          aws_s3_bucket.traffic_rules.arn,
          "${aws_s3_bucket.traffic_rules.arn}/*"
        ]
      },
      {
        Effect   = "Allow"
        Action   = ["aoss:APIAccessAll"]
        Resource = [aws_opensearchserverless_collection.vector_store.arn]
      }
    ]
  })
}

# 3. OpenSearch Serverless Security Policies
resource "aws_opensearchserverless_security_policy" "encryption" {
  name = "rag-encryption-policy"
  type = "encryption"
  policy = jsonencode({
    Rules = [{
      ResourceType = "collection"
      Resource     = ["collection/traffic-rules-collection"]
    }]
    AWSOwnedKey = true
  })
}

resource "aws_opensearchserverless_security_policy" "network" {
  name = "rag-network-policy"
  type = "network"
  policy = jsonencode([{
    Rules = [
      { ResourceType = "collection", Resource = ["collection/traffic-rules-collection"] },
      { ResourceType = "dashboard", Resource = ["collection/traffic-rules-collection"] }
    ]
    AllowFromPublic = true
  }])
}

resource "aws_opensearchserverless_access_policy" "data_access" {
  name = "rag-data-access"
  type = "data"
  policy = jsonencode([{
    Rules = [
      {
        ResourceType = "collection"
        Resource     = ["collection/traffic-rules-collection"]
        Permission   = ["aoss:*"]
      },
      {
        ResourceType = "index"
        Resource     = ["index/traffic-rules-collection/*"]
        Permission   = ["aoss:*"]
      }
    ]
    Principal = [
      aws_iam_role.bedrock_kb.arn,
      data.aws_caller_identity.current.arn
    ]
  }])
}

# 4. OpenSearch Serverless Collection
resource "aws_opensearchserverless_collection" "vector_store" {
  name = "traffic-rules-collection"
  type = "VECTORSEARCH"
  depends_on = [
    aws_opensearchserverless_security_policy.encryption,
    aws_opensearchserverless_security_policy.network
  ]
}

# 5. Bedrock Knowledge Base & Data Source
resource "aws_bedrockagent_knowledge_base" "traffic_kb" {
  name     = "traffic-rules-kb"
  role_arn = aws_iam_role.bedrock_kb.arn

  knowledge_base_configuration {
    type = "VECTOR"
    vector_knowledge_base_configuration {
      embedding_model_arn = "arn:aws:bedrock:ap-south-1::foundation-model/amazon.titan-embed-text-v2:0"
    }
  }

  storage_configuration {
    type = "OPENSEARCH_SERVERLESS"
    opensearch_serverless_configuration {
      collection_arn    = aws_opensearchserverless_collection.vector_store.arn
      vector_index_name = "bedrock-knowledge-base-default-index"
      field_mapping {
        vector_field   = "bedrock-knowledge-base-default-vector"
        text_field     = "AMAZON_BEDROCK_TEXT_CHUNK"
        metadata_field = "AMAZON_BEDROCK_METADATA"
      }
    }
  }

  depends_on = [
    aws_iam_role_policy.bedrock_kb_policy,
    aws_opensearchserverless_access_policy.data_access
  ]
}

resource "aws_bedrockagent_data_source" "traffic_s3" {
  knowledge_base_id = aws_bedrockagent_knowledge_base.traffic_kb.id
  name              = "traffic-rules-s3-source"

  data_source_configuration {
    type = "S3"
    s3_configuration {
      bucket_arn = aws_s3_bucket.traffic_rules.arn
    }
  }
}