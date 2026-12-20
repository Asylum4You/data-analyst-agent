# Data Analyst Agent

A conversational data analyst agent that lets you ask questions about CSV files in your Google Drive using plain language. The agent uses your Google Drive connection to retrieve files, then provides fixed tools to analyze the data with no arbitrary code execution.

## Features

- **Load CSV files** from Google Drive by file ID or shareable link
- **Describe columns** with data types, statistics, and samples
- **Filter rows** using various comparison operators
- **Compute group-by aggregates** (sum, mean, count, min, max, std, var)
- **Conversation memory** - remembers your file and context for follow-up questions
- **No arbitrary code execution** - only the four fixed data analysis tools

## Quick Start

### Prerequisites

1. **Mistral API Key** - Create one at [console.mistral.ai/api-keys](https://console.mistral.ai/api-keys)
2. **Google Drive Connector** - Connect your Google Drive in [Mistral Studio](https://console.mistral.ai/build/connectors)
3. **GitHub Repository** - For deploying the agent
4. **Python 3.12+** - For local development

### Local Development

```bash
# Clone or create the project
cd data-analyst-agent

# Create virtual environment
uv sync

# Set your API key
export MISTRAL_API_KEY="your-api-key"

# Run locally
uv run agents chat
```

### Minimal chat completion

`main.py` includes a runnable chat completion request using the official Python SDK (`mistralai`) and the `mistral-small-latest` model.

From the project folder:

1. Install the official SDK and sync the project's dependencies:
   ```bash
   uv add mistralai
   ```
2. Create an API key in [Mistral Studio](https://console.mistral.ai): open **API Keys**, select **New key**, enter a name and expiration, choose a connector access scope, then create and copy the key. The full key is shown only once.
3. Set the key in your terminal:
   ```bash
   export MISTRAL_API_KEY="your-api-key"
   ```
4. Run the request from the project folder:
   ```bash
   uv run python main.py
   ```

### Load a CSV File

```
You: Analyze this CSV: https://drive.google.com/file/d/1AbCdEfGhIjKlMnOpQrStUvWxYz/view?usp=sharing
Agent: Loading file... [uses load_csv_from_drive]
       Loaded! File has 1000 rows and 5 columns: [date, amount, category, region, status]
       Preview: [shows first 5 rows]
```

### Ask Questions

```
You: What are the column types?
Agent: [uses describe_data] 
       date: datetime64, amount: float64, category: object, region: object, status: object

You: Show me rows where amount > 1000
Agent: [uses filter_rows] 
       Found 150 rows. Preview: [shows matching rows]

You: What's the average amount by category?
Agent: [uses groupby_aggregate] 
       Category A: $1250, Category B: $890, Category C: $2100

You: What's the total for category A?
Agent: [remembers the file, uses filter_rows + groupby_aggregate]
       Total for Category A: $150,000
```

## Tools Reference

### 1. load_csv_from_drive

Load a CSV file from Google Drive.

**Parameters:**
- `file_id` (required): Google Drive file ID or full URL
- `filename` (optional): Name for reference

**Returns:**
- File metadata (rows, columns, shape)
- Data type information
- Preview of first 5 rows

**Examples:**
```python
# By file ID
load_csv_from_drive("1AbCdEfGhIjKlMnOpQrStUvWxYz")

# By URL
load_csv_from_drive("https://drive.google.com/file/d/1AbCdEfGhIjKlMnOpQrStUvWxYz/view")
```

### 2. describe_data

Describe the loaded dataset's structure and statistics.

**Parameters:**
- `columns` (optional): List of column names to describe (default: all)

**Returns:**
- For each column: dtype, null counts, unique values
- For numeric: min, max, mean, std, median
- For text: sample values, most common
- For dates: min/max dates

**Example:**
```python
describe_data()
describe_data(["amount", "category"])
```

### 3. filter_rows

Filter rows based on conditions.

**Parameters:**
- `column` (required): Column name to filter
- `operator` (required): One of: `eq`, `neq`, `gt`, `gte`, `lt`, `lte`, `contains`, `in`, `not_in`
- `value` (required): Value to compare against
- `additional_filters` (optional): List of additional filter dicts

**Returns:**
- Original and filtered row counts
- Preview of filtered rows

**Examples:**
```python
# Simple filter
filter_rows("amount", "gt", 1000)

# Multiple conditions
filter_rows(
    "status", "eq", "active",
    [{"column": "region", "operator": "eq", "value": "West"}]
)

# Text contains
filter_rows("category", "contains", "Electronics")

# In list
filter_rows("region", "in", ["North", "South"])
```

### 4. groupby_aggregate

Compute group-by aggregates.

**Parameters:**
- `group_by` (required): List of column names to group by
- `aggregates` (required): List of aggregate specifications
  - `column`: Column to aggregate
  - `operation`: One of: `sum`, `mean`, `count`, `min`, `max`, `std`, `var`
  - `name` (optional): Output column name

**Returns:**
- Number of groups
- Aggregated results as records

**Examples:**
```python
# Simple aggregation
 groupby_aggregate(
     ["category"],
     [{"column": "amount", "operation": "sum"}]
 )

# Multiple aggregates
 groupby_aggregate(
     ["region", "category"],
     [
         {"column": "amount", "operation": "sum", "name": "total"},
         {"column": "amount", "operation": "mean", "name": "avg"},
         {"column": "amount", "operation": "count", "name": "count"}
     ]
 )
```

## Deployment to Mistral Cloud

### Step 1: Create GitHub Repository

```bash
# Initialize git (if not already)
git init
git add .
git commit -m "Initial commit"

# Create repository on GitHub and push
git remote add origin https://github.com/your-username/data-analyst-agent.git
git push -u origin main
```

### Step 2: Connect Google Drive

1. Go to [Mistral Studio Connectors](https://console.mistral.ai/build/connectors)
2. Find "Google Drive" connector
3. Click "Connect" and authenticate with your Google account
4. Ensure the connector is enabled for your workspace

### Step 3: Deploy the Agent

```bash
# Make sure all files are committed and pushed
git add .
git commit -m "Ready for deployment"
git push

# Deploy to Mistral Cloud
uv run agents deploy
```

The deploy command will:
- Build a Docker image from your project
- Deploy it to Mistral Cloud
- Register the agent as a managed deployment
- Output a link to chat with your agent

### Step 4: Interact with Deployed Agent

```bash
# Chat with the deployed agent
uv run agents chat data-analyst-agent

# Or use it programmatically
python -c "
import asyncio
from mistralai import agents

async def main():
    agent = agents.Agent.load_from(agent_name='data-analyst-agent')
    result = await agent.run('Load my sales data from Google Drive')
    print(result.text)

asyncio.run(main())
"
```

## Interacting Through Vibe

Once deployed, you can interact with your agent through Mistral's Vibe interface:

1. **Vibe Code Web**: The deploy command outputs a link like:
   `https://chat.mistral.ai/managed-agents/data-analyst-agent?source=agents_api`

2. **Vibe Code Desktop**: Add your agent as a custom tool or conversation

3. **API Access**: Use the Session API for programmatic access

## Example Conversation

```
User: I have a sales CSV in my Google Drive: https://drive.google.com/file/d/abc123/view

Agent: Loading your sales data... 
       ✓ Loaded! Your file has 2,500 rows and 8 columns.
       Columns: date, product, quantity, price, region, salesperson, status, revenue
       
       Preview:
       | date       | product   | quantity | price | region | salesperson | status  | revenue |
       |------------|-----------|----------|-------|--------|-------------|---------|---------|
       | 2024-01-01 | Widget A  | 10       | 19.99 | East   | John        | active  | 199.90  |
       | 2024-01-01 | Widget B  | 5        | 29.99 | West   | Sarah       | active  | 149.95  |
       ...

User: What are my top 5 products by revenue?

Agent: [uses groupby_aggregate]
       Your top 5 products by revenue:
       1. Widget X: $125,000
       2. Widget A: $95,000
       3. Widget Z: $85,000
       4. Widget B: $75,000
       5. Widget C: $65,000

User: Show me only active sales in the East region

Agent: [uses filter_rows]
       Found 1,250 active sales in East region.
       Total revenue: $250,000
       
       Sample:
       | date       | product   | quantity | price | region | salesperson | status | revenue |
       |------------|-----------|----------|-------|--------|-------------|--------|---------|
       | 2024-01-01 | Widget A  | 10       | 19.99 | East   | John        | active | 199.90  |
       ...

User: What's the average price per product?

Agent: [uses groupby_aggregate on already-loaded data]
       Average price by product:
       - Widget A: $19.99
       - Widget B: $29.99
       - Widget X: $49.99
       - Widget Z: $39.99
       - Widget C: $24.99
```

## Project Structure

```
data-analyst-agent/
├── main.py           # Agent definition and tools
├── pyproject.toml   # Project configuration
├── Dockerfile        # Container configuration
├── .python-version   # Python version
├── .gitignore        # Git ignore rules
└── README.md         # This file
```

## Troubleshooting

### Google Drive Connection Issues

- **Error: "Connector not available"** - Ensure Google Drive connector is connected in Mistral Studio
- **Error: "File not found"** - Verify the file ID and that it's shared with your account
- **Error: "Permission denied"** - Make sure the file is shared with your Google account

### Deployment Issues

- **Error: "No Dockerfile"** - Run `agents deploy` from the project directory
- **Error: "Agent not found"** - Check the agent name matches your `name=` in main.py
- **Error: "Hardened deployment refused"** - Your agent uses OBO (On-Behalf-Of), which requires hardening. This is normal.

### Local Development Issues

- **Error: "MISTRAL_API_KEY not set"** - Set the environment variable: `export MISTRAL_API_KEY=your-key`
- **Error: "Module not found"** - Run `uv sync` to install dependencies

## Security Notes

- The agent only has access to files you've shared with your connected Google Drive
- No arbitrary code execution - only the four fixed tools
- Conversation data is stored by Mistral for the session duration
- File contents are processed in memory and not stored permanently

## Customization

To modify the agent:

1. **Change model**: Edit `model=` in the Agent definition
2. **Add instructions**: Modify the `instructions=` parameter
3. **Add tools**: Define new `@agents.tool` functions and add to `tools=`
4. **Change connectors**: Update `connectors=` list

## License

MIT License - Feel free to use, modify, and deploy this agent.

## Support

For issues with:
- **Agent SDK**: Check [Mistral Agent SDK Docs](https://docs.mistral.ai/studio/agents/getting-started/quickstart)
- **Deployment**: Check [Mistral Cloud Docs](https://docs.mistral.ai/studio/workflows/managing-workflows-in-production/managed-deployments)
- **Google Drive**: Check [Google Drive Connector Docs](https://docs.mistral.ai/studio/connectors/providers/google)
