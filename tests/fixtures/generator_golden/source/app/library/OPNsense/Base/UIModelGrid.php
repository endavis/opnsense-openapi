<?php

namespace OPNsense\Base;

/**
 * Paging and sorting of a model grid.
 */
class UIModelGrid
{
    public function fetchBindRequest($request, $fields = null, $defaultSort = null)
    {
        $itemsPerPage = $request->get('rowCount', 'int', -1);
        $currentPage = $request->get('current', 'int', 1);
        if ($request->hasPost('sort')) {
            $sort = $request->get('sort');
        }
        return $this->fetch($itemsPerPage, $currentPage);
    }
}
