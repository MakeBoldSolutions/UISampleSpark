namespace UISampleSpark.UI.Endpoints;

/// <summary>
/// Minimal API endpoints for department queries.
/// Routes mirror the former DepartmentApiController: /api/department
/// </summary>
public static class DepartmentEndpoints
{
    /// <summary>Registers department query endpoints on the given route builder.</summary>
    public static IEndpointRouteBuilder MapDepartmentApi(this IEndpointRouteBuilder app)
    {
        var group = app.MapGroup("api/department")
            .WithTags("Department")
            .AddEndpointFilter<ApiKeyEndpointFilter>()
            .RequireRateLimiting("PerIpLimit");

        group.MapGet("", GetAllAsync)
            .WithName("ListDepartments")
            .WithSummary("List departments")
            .WithDescription("Returns all departments. Set `includeEmployees=true` to embed the full employee list in each department object.")
            .Produces<IEnumerable<DepartmentDto>>(StatusCodes.Status200OK)
            .ProducesProblem(StatusCodes.Status401Unauthorized);

        group.MapGet("{id:int}", GetByIdAsync)
            .WithName("GetDepartment")
            .WithSummary("Get department by ID")
            .WithDescription("Returns the department matching the given numeric ID. Optionally includes the employee roster via query parameter.")
            .Produces<DepartmentDto>(StatusCodes.Status200OK)
            .ProducesProblem(StatusCodes.Status401Unauthorized)
            .ProducesProblem(StatusCodes.Status404NotFound);

        group.MapPost("", CreateAsync).WithName("CreateDepartment")
            .WithSummary("Create a department")
            .Produces<DepartmentDto>(StatusCodes.Status201Created)
            .ProducesProblem(StatusCodes.Status400BadRequest);
        group.MapPut("{id:int}", UpdateAsync).WithName("UpdateDepartment")
            .WithSummary("Update a department")
            .Produces<DepartmentDto>()
            .ProducesProblem(StatusCodes.Status400BadRequest);
        group.MapDelete("{id:int}", DeleteAsync).WithName("DeleteDepartment")
            .WithSummary("Delete an empty department")
            .Produces<DepartmentResponse>()
            .ProducesProblem(StatusCodes.Status400BadRequest);

        return app;
    }

    private static async Task<IResult> GetAllAsync(
        IEmployeeService employeeService,
        CancellationToken cancellationToken,
        [Microsoft.AspNetCore.Mvc.FromQuery] bool includeEmployees = false)
    {
        var departments = await employeeService.GetDepartmentsAsync(includeEmployees, cancellationToken).ConfigureAwait(false);
        return Results.Ok(departments);
    }

    private static async Task<IResult> CreateAsync(DepartmentInput input, IDepartmentService service, CancellationToken cancellationToken)
    {
        DepartmentResponse response = await service.SaveAsync(null, input.Name, input.Description, cancellationToken).ConfigureAwait(false);
        return response.Success
            ? Results.Created($"/api/department/{response.Resource!.Id}", response.Resource)
            : InvalidMutation(response);
    }

    private static async Task<IResult> UpdateAsync(int id, DepartmentInput input, IDepartmentService service, CancellationToken cancellationToken)
    {
        DepartmentResponse response = await service.SaveAsync(id, input.Name, input.Description, cancellationToken).ConfigureAwait(false);
        return response.Success ? Results.Ok(response.Resource) : InvalidMutation(response);
    }

    private static async Task<IResult> DeleteAsync(int id, IDepartmentService service, CancellationToken cancellationToken)
    {
        DepartmentResponse response = await service.DeleteAsync(id, cancellationToken).ConfigureAwait(false);
        return response.Success ? Results.Ok(response) : InvalidMutation(response);
    }

    private static IResult InvalidMutation(DepartmentResponse response) => Results.Problem(
        statusCode: StatusCodes.Status400BadRequest, title: "Department could not be changed", detail: response.Message);

    private static async Task<IResult> GetByIdAsync(
        int id,
        IEmployeeService employeeService,
        CancellationToken cancellationToken)
    {
        DepartmentDto department = await employeeService.FindDepartmentByIdAsync(id, cancellationToken).ConfigureAwait(false);
        return department is null
            ? Results.NotFound(new { error = "Department not found" })
            : Results.Ok(department);
    }
}

/// <summary>Editable department fields; the server assigns identifiers.</summary>
public sealed record DepartmentInput(string? Name, string? Description);
