using UISampleSpark.Core.Interfaces;
using UISampleSpark.Core.Models;

namespace UISampleSpark.UI.Pages.Garden.Employees;

/// <summary>The paged employee list.</summary>
/// <param name="service">Reads employees.</param>
public class IndexModel(IEmployeeService service) : EmployeePageModel(service)
{
    /// <summary>How many employees a page shows.</summary>
    public const int PageSize = 10;

    /// <summary>The current page, starting at 1.</summary>
    [BindProperty(SupportsGet = true)]
    public int PageNumber { get; set; } = 1;

    /// <summary>The employees on this page.</summary>
    public IReadOnlyList<EmployeeDto> Employees { get; private set; } = [];

    /// <summary>The number of employees on all pages.</summary>
    public int Total { get; private set; }

    /// <summary>The number of pages, at least 1.</summary>
    public int PageCount => Math.Max(1, (Total + PageSize - 1) / PageSize);

    /// <summary>Loads one page. A page number out of range shows the nearest page.</summary>
    /// <param name="token">Stops the work when the visitor leaves.</param>
    public async Task OnGetAsync(CancellationToken token)
    {
        Total = await Service.CountEmployeesAsync(token);
        PageNumber = Math.Clamp(PageNumber, 1, PageCount);
        Employees = [.. await Service.GetEmployeesAsync(new PagingParameterModel { PageNumber = PageNumber, PageSize = PageSize }, token)];
    }
}
