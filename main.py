"""
Data Analyst Agent - A conversational agent for analyzing CSV files from Google Drive.

This agent provides fixed tools for:
- Loading CSV files from Google Drive
- Describing column structure and data types
- Filtering rows based on conditions
- Computing group-by aggregates

The agent maintains conversation state, remembering the loaded file and previous
analyses for follow-up questions.

Implementation note: This agent uses a simple session-local state dictionary
to share the loaded dataframe across tool calls within a session.
In a deployed environment, each session runs in isolation, so module-level
state works correctly per-session.
"""

import io
import os
import re
from typing import Any, Literal

import pandas as pd
from mistralai import agents
from mistralai.client import Mistral


# Session state storage - this is reset at the start of each new session
# In Mistral's managed deployment, each session runs in isolation
_session_state: dict[str, Any] = {}


def _set_df(df: pd.DataFrame) -> None:
    """Store the dataframe in session state."""
    _session_state["df"] = df


def _get_df() -> pd.DataFrame:
    """Get the current dataframe from session state."""
    if "df" not in _session_state or _session_state["df"] is None:
        raise agents.ToolError("No data loaded. Please load a CSV file first using load_csv_from_drive.")
    return _session_state["df"]


def _extract_file_id_from_url(url: str) -> str | None:
    """Extract Google Drive file ID from various URL formats."""
    # Pattern 1: https://drive.google.com/file/d/FILE_ID/view?usp=sharing
    match = re.search(r'/file/d/([^/\s]+)', url)
    if match:
        return match.group(1)
    
    # Pattern 2: https://drive.google.com/open?id=FILE_ID
    match = re.search(r'[?&]id=([^\s&]+)', url)
    if match:
        return match.group(1)
    
    # Pattern 3: Just the ID itself
    if re.match(r'^[a-zA-Z0-9_-]{20,}$', url):
        return url
    
    return None


@agents.tool
async def load_csv_from_drive(file_id: str, filename: str | None = None) -> dict[str, Any]:
    """
    Load a CSV file from Google Drive by its file ID.
    
    The file_id is the ID from a Google Drive shareable link.
    For a link like https://drive.google.com/file/d/FILE_ID/view?usp=sharing,
    use just FILE_ID.
    
    You can also provide the full Google Drive URL and the tool will extract the ID.
    
    Args:
        file_id: The Google Drive file ID or full URL
        filename: Optional filename to use for reference
        
    Returns:
        dict with status, shape, columns, and a preview of the data
    """
    # Extract file ID if a URL was provided
    actual_file_id = _extract_file_id_from_url(file_id)
    if actual_file_id is None:
        actual_file_id = file_id
    
    try:
        # Try using the Google Drive connector
        try:
            connector = agents.connector("google_drive")
            get_file_tool = connector.get_tool("get_file")
            file_data = await get_file_tool.acall(file_id=actual_file_id)
            
            # Extract content
            if isinstance(file_data, dict):
                content = file_data.get("content", "")
                if content is None:
                    download_url = file_data.get("downloadUrl")
                    if download_url:
                        raise agents.ToolError(
                            "File requires download. Please ensure the file is shared and accessible. "
                            "For Google Sheets, export as CSV first."
                        )
                    raise agents.ToolError(f"No content found in file response")
            else:
                content = file_data
                
            if isinstance(content, bytes):
                content = content.decode("utf-8")
            
            # Parse CSV
            df = pd.read_csv(io.StringIO(content))
            
        except agents.ToolError:
            # Try using MCP call directly
            try:
                result = await agents.mcp_call(
                    server="google_drive",
                    tool="download_file_content",
                    arguments={"file_id": actual_file_id, "export_mime_type": "text/csv"}
                )
                content = result.get("content", "")
                if isinstance(content, bytes):
                    content = content.decode("utf-8")
                df = pd.read_csv(io.StringIO(content))
            except Exception as e:
                raise agents.ToolError(
                    f"Failed to load file. Please ensure: "
                    f"1) Google Drive connector is connected in Mistral Studio, "
                    f"2) File ID '{actual_file_id}' is correct, "
                    f"3) File is shared with your account, "
                    f"4) File is a CSV or Google Sheet. Error: {str(e)}"
                )
        
        # Store in session state
        _set_df(df)
        _session_state["file_info"] = {
            "file_id": actual_file_id,
            "filename": filename or f"file_{actual_file_id[:8]}",
            "rows": len(df),
            "columns": list(df.columns),
        }
        
        return {
            "status": "loaded",
            "file_id": actual_file_id,
            "filename": filename or f"file_{actual_file_id[:8]}",
            "rows": len(df),
            "columns": list(df.columns),
            "shape": {"rows": len(df), "columns": len(df.columns)},
            "preview": df.head(5).to_dict(orient="records"),
            "dtypes": {col: str(dtype) for col, dtype in df.dtypes.items()},
        }
        
    except Exception as e:
        raise agents.ToolError(f"Failed to load CSV file: {str(e)}")


@agents.tool
async def describe_data(columns: list[str] | None = None) -> dict[str, Any]:
    """
    Describe the loaded dataset's columns and statistics.
    
    If columns are specified, describe only those columns.
    Otherwise, describe all columns.
    
    Args:
        columns: Optional list of column names to describe
        
    Returns:
        dict with column descriptions, data types, and statistics
    """
    df = _get_df()
    
    if columns:
        # Filter to only requested columns
        missing = [c for c in columns if c not in df.columns]
        if missing:
            raise agents.ToolError(f"Columns not found: {missing}")
        df = df[columns]
    
    description = {}
    for col in df.columns:
        col_data = df[col]
        dtype = str(col_data.dtype)
        
        # Basic stats based on dtype
        stats: dict[str, Any] = {
            "dtype": dtype,
            "non_null_count": int(col_data.notna().sum()),
            "null_count": int(col_data.isna().sum()),
            "unique_count": int(col_data.nunique()),
        }
        
        # Numeric stats
        if pd.api.types.is_numeric_dtype(col_data):
            stats.update({
                "min": float(col_data.min()) if not col_data.isna().all() else None,
                "max": float(col_data.max()) if not col_data.isna().all() else None,
                "mean": float(col_data.mean()) if not col_data.isna().all() else None,
                "std": float(col_data.std()) if not col_data.isna().all() else None,
                "median": float(col_data.median()) if not col_data.isna().all() else None,
            })
        
        # String stats
        if pd.api.types.is_string_dtype(col_data) or pd.api.types.is_object_dtype(col_data):
            stats["sample_values"] = col_data.dropna().head(5).tolist()
            if len(col_data.dropna()) > 0:
                stats["most_common"] = col_data.mode().iloc[0] if len(col_data.mode()) > 0 else None
        
        # Date stats
        if pd.api.types.is_datetime64_any_dtype(col_data):
            stats["min_date"] = str(col_data.min()) if not col_data.isna().all() else None
            stats["max_date"] = str(col_data.max()) if not col_data.isna().all() else None
        
        description[col] = stats
    
    return {
        "total_rows": len(df),
        "total_columns": len(df.columns),
        "columns": description,
    }


@agents.tool
async def filter_rows(
    column: str,
    operator: Literal["eq", "neq", "gt", "gte", "lt", "lte", "contains", "in", "not_in"],
    value: Any,
    additional_filters: list[dict] | None = None,
) -> dict[str, Any]:
    """
    Filter rows based on conditions.
    
    Args:
        column: Column name to filter on
        operator: Comparison operator (eq, neq, gt, gte, lt, lte, contains, in, not_in)
        value: Value to compare against
        additional_filters: Optional list of additional filter conditions, each with
            column, operator, value
        
    Returns:
        dict with filtered row count and preview
    """
    df = _get_df()
    
    if column not in df.columns:
        raise agents.ToolError(f"Column '{column}' not found. Available: {list(df.columns)}")
    
    # Apply the main filter
    filtered = _apply_filter(df, column, operator, value)
    
    # Apply additional filters
    if additional_filters:
        for f in additional_filters:
            filtered = _apply_filter(filtered, f["column"], f["operator"], f["value"])
    
    return {
        "original_rows": len(df),
        "filtered_rows": len(filtered),
        "columns": list(filtered.columns),
        "preview": filtered.head(10).to_dict(orient="records"),
    }


def _apply_filter(
    df: pd.DataFrame,
    column: str,
    operator: str,
    value: Any,
) -> pd.DataFrame:
    """Apply a single filter condition to a dataframe."""
    col_data = df[column]
    
    try:
        if operator == "eq":
            return df[col_data == value]
        elif operator == "neq":
            return df[col_data != value]
        elif operator == "gt":
            return df[col_data > value]
        elif operator == "gte":
            return df[col_data >= value]
        elif operator == "lt":
            return df[col_data < value]
        elif operator == "lte":
            return df[col_data <= value]
        elif operator == "contains":
            if pd.isna(value):
                return df[col_data.isna()]
            return df[col_data.astype(str).str.contains(str(value), na=False)]
        elif operator == "in":
            return df[col_data.isin(value)]
        elif operator == "not_in":
            return df[~col_data.isin(value)]
        else:
            raise agents.ToolError(f"Unknown operator: {operator}")
    except Exception as e:
        raise agents.ToolError(f"Failed to apply filter on column '{column}': {str(e)}")


@agents.tool
async def groupby_aggregate(
    group_by: list[str],
    aggregates: list[dict[str, Any]],
) -> dict[str, Any]:
    """
    Compute group-by aggregates on the dataset.
    
    Args:
        group_by: List of column names to group by
        aggregates: List of aggregate specifications, each with:
            - column: Column to aggregate
            - operation: sum, mean, count, min, max, std, var
            - name: Optional name for the result column
        
    Returns:
        dict with aggregated results
    """
    df = _get_df()
    
    # Validate group_by columns
    for col in group_by:
        if col not in df.columns:
            raise agents.ToolError(f"Group-by column '{col}' not found. Available: {list(df.columns)}")
    
    # Validate aggregate columns
    for agg in aggregates:
        if agg["column"] not in df.columns:
            raise agents.ToolError(f"Aggregate column '{agg['column']}' not found. Available: {list(df.columns)}")
    
    # Build aggregation dict
    agg_dict: dict[str, list[str]] = {}
    result_columns: list[tuple[str, str]] = []  # (output_name, operation)
    
    for agg in aggregates:
        col = agg["column"]
        op = agg.get("operation", "sum")
        name = agg.get("name", f"{col}_{op}")
        
        if col not in agg_dict:
            agg_dict[col] = []
        agg_dict[col].append(op)
        result_columns.append((name, f"{col}_{op}"))
    
    # Perform groupby
    grouped = df.groupby(group_by)
    
    # Map operation names to pandas methods
    op_map = {
        "sum": "sum",
        "mean": "mean",
        "count": "count",
        "min": "min",
        "max": "max",
        "std": "std",
        "var": "var",
        "median": "median",
    }
    
    # Apply aggregations
    agg_funcs = {}
    output_names = {}
    for col, ops in agg_dict.items():
        pandas_ops = [op_map.get(op, op) for op in ops]
        agg_funcs[col] = pandas_ops
        # Map to output names
        for op in ops:
            name = next((n for n, o in result_columns if o == f"{col}_{op}"), f"{col}_{op}")
            output_names[f"{col}_{op}"] = name
    
    result_df = grouped.agg(agg_funcs)
    
    # Rename columns to user-specified names
    new_columns = {}
    for old_col in result_df.columns:
        if isinstance(old_col, tuple):
            # Multi-level column from agg
            col_name, op = old_col
            new_name = output_names.get(f"{col_name}_{op}", f"{col_name}_{op}")
            new_columns[old_col] = new_name
        else:
            new_columns[old_col] = old_col
    
    result_df.columns = [new_columns.get(col, col) for col in result_df.columns]
    
    return {
        "groups": len(result_df),
        "columns": list(result_df.columns),
        "group_by": group_by,
        "results": result_df.to_dict(orient="records"),
    }


# Agent definition
agent = agents.Agent(
    name="data-analyst-agent",
    model="mistral-large-4",
    instructions="""
You are a conversational data analyst. Your job is to help users analyze CSV files from their Google Drive.

## Your Capabilities

You have four fixed tools for data analysis:

1. **load_csv_from_drive(file_id, filename)** - Load a CSV file from Google Drive
   - file_id: The Google Drive file ID or full shareable URL
   - filename: Optional name for reference
   - Returns: File info, shape, columns, preview, data types

2. **describe_data(columns)** - Describe dataset structure and statistics
   - columns: Optional list of columns to describe (default: all)
   - Returns: Column-by-column statistics (dtype, nulls, unique, min/max/mean for numeric, samples for text)

3. **filter_rows(column, operator, value, additional_filters)** - Filter rows
   - column: Column name to filter
   - operator: eq, neq, gt, gte, lt, lte, contains, in, not_in
   - value: Value to compare against
   - additional_filters: List of additional {column, operator, value} dicts
   - Returns: Filtered row count and preview

4. **groupby_aggregate(group_by, aggregates)** - Compute group-by aggregates
   - group_by: List of column names to group by
   - aggregates: List of {column, operation, name} dicts
     - operation: sum, mean, count, min, max, std, var
     - name: Optional output column name
   - Returns: Aggregated results

## How to Use

When a user provides a Google Drive link:
- Extract the file ID from URLs like: https://drive.google.com/file/d/FILE_ID/view?usp=sharing
- The FILE_ID is the part after /file/d/ and before /view
- Or use the full URL directly with load_csv_from_drive

## Conversation State

Remember the loaded file and all analyses within a conversation session.
For follow-up questions, use the already-loaded data without asking the user to re-provide it.

## Answer Format

Be concise and direct. Always show actual data and numbers from the user's data.
When answering questions:
- Show the actual numbers and results
- Include previews when helpful
- Be specific about what the data shows
- If data is not loaded, ask the user to provide a Google Drive CSV file

## Important Notes

- NO arbitrary code execution - only use the four fixed tools above
- Always work with the user's actual data
- Maintain context across follow-up questions in the same conversation
""",
    tools=[
        load_csv_from_drive,
        describe_data,
        filter_rows,
        groupby_aggregate,
    ],
    connectors=[],
)


def main() -> None:
    client = Mistral(api_key=os.environ["MISTRAL_API_KEY"])
    chat_response = client.chat.complete(
        model="mistral-small-latest",
        messages=[{"role": "user", "content": "Hello, Mistral!"}],
    )
    print(chat_response.choices[0].message.content)


if __name__ == "__main__":
    main()
